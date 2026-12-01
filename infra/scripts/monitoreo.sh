#!/usr/bin/env bash
# Bot de monitoreo por Telegram, desde adentro del VPS. Cron (usuario deploy), ver infra/README.md:
#   */5 * * * *  /srv/casa/scripts/monitoreo.sh            → chequeos; avisa solo cuando algo cambia
#   0 12 * * *   /srv/casa/scripts/monitoreo.sh resumen    → resumen diario (9:00 de Argentina)
# Opcional: "prueba" manda un mensaje de prueba; SIMULAR=1 imprime en vez de mandar.
# Necesita /srv/casa/monitoreo.env (chmod 600) con TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID.
# Los mensajes nunca llevan datos personales: solo números de pedido y cantidades.
set -uo pipefail

MODO=${1:-chequeo}
ENTORNO=produccion
DIR=/srv/casa/$ENTORNO
ESTADO=${ESTADO_DIR:-/var/lib/casa-monitoreo}
DOMINIO=casadelasbaterias.com.ar
LIMITE_DISCO=${LIMITE_DISCO:-85}       # % de uso
LIMITE_SSL_DIAS=14
LIMITE_OUTBOX_MIN=15   # un mensaje pendiente hace más de esto = el worker no anda

# shellcheck disable=SC1091
[ -f /srv/casa/monitoreo.env ] && . /srv/casa/monitoreo.env
mkdir -p "$ESTADO"

enviar() {
  if [ "${SIMULAR:-0}" = 1 ] || [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
    printf '%s\n---\n' "$1"
    return
  fi
  curl -s -m 15 -o /dev/null "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=$1" \
    --data-urlencode "disable_web_page_preview=true"
}

# Recuerda el último resultado de cada chequeo y avisa solo en los cambios.
#   registrar <nombre> <ok|falla> <texto de la falla> <texto de la recuperación>
registrar() {
  local nombre=$1 resultado=$2 archivo="$ESTADO/$1" antes
  antes=$(cat "$archivo" 2>/dev/null || echo ok)
  if [ "$resultado" = falla ] && [ "$antes" = ok ]; then
    enviar "🔴 $3"
  elif [ "$resultado" = ok ] && [ "$antes" = falla ]; then
    enviar "✅ $4"
  fi
  echo "$resultado" > "$archivo"
}

compose() { (cd "$DIR" && TAG=$(cat .tag-actual) docker compose --env-file .env "$@" 2>/dev/null); }
sql() { compose exec -T db psql -U casa -d casa -Atc "$1" | tr -d '\r'; }
puerto_api() { grep -E '^PUERTO_API=' "$DIR/.env" | cut -d= -f2 | tr -d ' "'; }

chequear_contenedores() {
  local svc estado
  for svc in backend worker frontend db; do
    estado=$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' \
      "casa-$ENTORNO-$svc-1" 2>/dev/null || echo "no existe")
    case "$estado" in
      "running "|"running healthy") registrar "contenedor-$svc" ok "" "El servicio $svc volvió a andar." ;;
      "running starting") ;;  # recién reiniciado: se mira en la próxima vuelta
      *) registrar "contenedor-$svc" falla \
           "El servicio $svc de producción no está andando ($estado). Revisá con: docker ps -a" \
           "El servicio $svc volvió a andar." ;;
    esac
  done
}

chequear_api() {
  local r
  r=$(curl -s -m 10 "http://127.0.0.1:$(puerto_api)/api/v1/salud" || true)
  if [ "$r" = '{"estado":"ok"}' ]; then
    registrar api ok "" "La API responde de nuevo y llega a la base."
  else
    registrar api falla "La API de producción no responde bien: ${r:-sin respuesta}." \
      "La API responde de nuevo y llega a la base."
  fi
}

chequear_disco() {
  local uso
  uso=$(df --output=pcent / | tail -1 | tr -dc '0-9')
  if [ "$uso" -ge "$LIMITE_DISCO" ]; then
    registrar disco falla "El disco del VPS está al ${uso}%. Limpiá imágenes viejas: docker image prune -a" \
      "El disco bajó al ${uso}%."
  else
    registrar disco ok "" "El disco bajó al ${uso}%."
  fi
}

chequear_mails() {
  local fallidos trabados
  fallidos=$(sql "select count(*) from outbox_mensajes where estado='fallido'")
  trabados=$(sql "select count(*) from outbox_mensajes where estado='pendiente'
                  and creado_en < now() - interval '$LIMITE_OUTBOX_MIN minutes'")
  [ -z "$fallidos" ] && return  # sin base: ya avisa el chequeo de la API
  if [ "$trabados" -gt 0 ]; then
    registrar outbox falla "Hay $trabados mails/avisos esperando hace más de $LIMITE_OUTBOX_MIN min: el worker puede estar trabado o Resend caído." \
      "Los mails pendientes ya salieron."
  else
    registrar outbox ok "" "Los mails pendientes ya salieron."
  fi
  local antes
  antes=$(cat "$ESTADO/outbox-fallidos" 2>/dev/null || echo "$fallidos")
  if [ "$fallidos" -gt "$antes" ]; then
    enviar "🔴 $((fallidos - antes)) mail(s) no se pudieron mandar después de todos los reintentos. Mirá ultimo_error en outbox_mensajes."
  fi
  echo "$fallidos" > "$ESTADO/outbox-fallidos"
}

chequear_alertas() {
  local abiertas antes numeros
  abiertas=$(sql "select count(*) from alertas where resuelta_en is null")
  [ -z "$abiertas" ] && return
  antes=$(cat "$ESTADO/alertas" 2>/dev/null || echo 0)
  if [ "$abiertas" -gt "$antes" ]; then
    numeros=$(sql "select string_agg('#'||p.numero, ', ' order by a.creado_en desc) from alertas a
                   join pedidos p on p.id=a.pedido_id where a.resuelta_en is null")
    enviar "⚠️ Hay una alerta de pago nueva para revisar en el panel (Alertas). Pedidos: $numeros"
  fi
  echo "$abiertas" > "$ESTADO/alertas"
}

dias_ssl() {
  local fin
  # Se lee el certificado que sirve Nginx (no hace falta ser root para leerlo).
  fin=$(echo | openssl s_client -connect 127.0.0.1:443 -servername "$DOMINIO" 2>/dev/null         | openssl x509 -enddate -noout 2>/dev/null | cut -d= -f2)
  [ -z "$fin" ] && { echo "?"; return; }
  echo $(( ($(date -d "$fin" +%s) - $(date +%s)) / 86400 ))
}

chequear_ssl() {
  local dias
  dias=$(dias_ssl)
  [ "$dias" = "?" ] && return
  if [ "$dias" -lt "$LIMITE_SSL_DIAS" ]; then
    registrar ssl falla "El certificado HTTPS vence en $dias días y certbot no lo renovó. Probá: certbot renew" \
      "El certificado HTTPS se renovó."
  else
    registrar ssl ok "" "El certificado HTTPS se renovó."
  fi
}

resumen() {
  local problemas ayer pendientes abiertas uso
  problemas=$(grep -lx falla "$ESTADO"/* 2>/dev/null | xargs -r -n1 basename | paste -sd, -)
  ayer=$(sql "select count(*) from pedidos where (creado_en at time zone 'America/Argentina/Buenos_Aires')::date
              = (now() at time zone 'America/Argentina/Buenos_Aires')::date - 1")
  pendientes=$(sql "select count(*) from pedidos where estado='pendiente_pago'")
  abiertas=$(sql "select count(*) from alertas where resuelta_en is null")
  uso=$(df --output=pcent / | tail -1 | tr -d ' ')
  enviar "$( [ -z "$problemas" ] && echo '☀️ Buen día. Todo anda bien.' || echo "☀️ Buen día. Sigue con problemas: $problemas")
Pedidos de ayer: ${ayer:-?}
Esperando pago: ${pendientes:-?}
Alertas de pago abiertas: ${abiertas:-?}
Disco: $uso · Certificado: $(dias_ssl) días"
}

case "$MODO" in
  chequeo)
    chequear_contenedores
    chequear_api
    chequear_disco
    chequear_mails
    chequear_alertas
    chequear_ssl
    ;;
  resumen) resumen ;;
  prueba) enviar "🤖 Bot de monitoreo de La Casa de las Baterías conectado." ;;
  *) echo "Uso: monitoreo.sh [chequeo|resumen|prueba]"; exit 1 ;;
esac
