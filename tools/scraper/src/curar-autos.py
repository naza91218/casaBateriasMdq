"""
Corrige y completa data/import/compatibilidades.csv (2026-11-30).

1. Arregla los nombres que el OCR del catálogo de Sermat leyó mal ("R.jnto" → Punto, "(3" → C3).
2. Pasa Jeep, Dodge y RAM a su marca (en el catálogo venían dentro de Chrysler).
3. Separa los diésel que venían pegados al nombre ("206D" → 206, motor Diésel).
4. Saca lo que no se pudo identificar y las marcas que casi no circulan en Argentina.
5. Suma los modelos actuales más vendidos en Argentina que no estaban. Esas filas llevan
   fuente "Agregado (confirmar con Mateo)": la medida sale del patrón del catálogo
   (nafta chico 12x45|12x55, nafta mediano 12x65|12x70, diésel 12x75|12x80, pick-up 12x90 alta).

Uso: python tools/scraper/src/curar-autos.py   (reescribe el CSV; deja copia .antes.csv)
"""
import csv
import shutil
from collections import OrderedDict

RUTA = 'data/import/compatibilidades.csv'
CONFIRMAR = 'Agregado (confirmar con Mateo)'

# (marca, modelo) → (marca, modelo, motor o None para dejar el que tenía). None = borrar.
RENOMBRAR = {
    # Fiat
    ('Fiat', '12 5'): ('Fiat', '125', None),
    ('Fiat', 'BRA\\0'): ('Fiat', 'Bravo', None),
    ('Fiat', 'FK Jrino'): ('Fiat', 'Fiorino', None),
    ('Fiat', 'R.jnto'): ('Fiat', 'Punto', None),
    ('Fiat', 'Recatta'): ('Fiat', 'Regatta', None),
    ('Fiat', 'L.w'): None, ('Fiat', 'T-LA'): None, ('Fiat', 'Tro'): None,
    ('Fiat', 'Qloo'): None, ('Fiat', 'Rorino'): None, ('Fiat', 'S00L'): None,
    ('Fiat', 'Brio'): None,
    # Ford
    ('Ford', '(1416'): ('Ford', 'Cargo 1416', None),
    ('Ford', '(1716'): ('Ford', 'Cargo 1716', None),
    ('Ford', '(1722'): ('Ford', 'Cargo 1722', None),
    ('Ford', '(1730'): ('Ford', 'Cargo 1730', None),
    ('Ford', '(1733'): ('Ford', 'Cargo 1733', None),
    ('Ford', '0720'): ('Ford', 'Cargo 720', None),
    ('Ford', 'Cargo (914'): ('Ford', 'Cargo 914', None),
    ('Ford', '* Transit 120'): ('Ford', 'Transit', 'Diésel'),
    ('Ford', 'Eco Sport'): ('Ford', 'EcoSport', None),
    ('Ford', 'Dut Y'): ('Ford', 'F-100 Duty', None),
    ('Ford', 'Floo'): ('Ford', 'F-100', None),
    ('Ford', 'Floo (mwm)'): ('Ford', 'F-100', 'Diésel MWM'),
    ('Ford', 'Kuga Floo (maxion)'): ('Ford', 'F-100', 'Diésel Maxion'),
    ('Ford', '350'): ('Ford', 'F-350', None),
    ('Ford', 'Fusion Ka'): ('Ford', 'Fusion', None),
    ('Ford', '190'): None, ('Ford', 'Q625'): None,
    # Chevrolet
    ('Chevrolet', 'Ayeo'): ('Chevrolet', 'Aveo', None),
    ('Chevrolet', 'S0NIC'): ('Chevrolet', 'Sonic', None),
    ('Chevrolet', 'Montana N'): ('Chevrolet', 'Montana', None),
    ('Chevrolet', 'Camion NPR'): ('Chevrolet', 'NPR', None),
    ('Chevrolet', 'Trailblazer D'): ('Chevrolet', 'Trailblazer', 'Diésel'),
    ('Chevrolet', 'LUV D'): ('Chevrolet', 'LUV', 'Diésel'),
    ('Chevrolet', '510'): None,
    # Chrysler → Jeep / Dodge / RAM
    ('Chrysler', 'Compass'): ('Jeep', 'Compass', None),
    ('Chrysler', 'Grand Oierokee'): ('Jeep', 'Grand Cherokee', None),
    ('Chrysler', 'Oierokee'): ('Jeep', 'Cherokee', None),
    ('Chrysler', 'Patriot'): ('Jeep', 'Patriot', None),
    ('Chrysler', 'Renegade'): ('Jeep', 'Renegade', None),
    ('Chrysler', 'Wrangl.er'): ('Jeep', 'Wrangler', None),
    ('Chrysler', '.kyjrney'): ('Dodge', 'Journey', None),
    ('Chrysler', 'Dakota'): ('Dodge', 'Dakota', None),
    ('Chrysler', 'RAM'): ('RAM', '1500', None),
    # Citroën
    ('Citroën', '(3'): ('Citroën', 'C3', None),
    ('Citroën', '(4'): ('Citroën', 'C4', None),
    ('Citroën', '(4 Lounge'): ('Citroën', 'C4 Lounge', None),
    ('Citroën', '(4-AIRCROSS'): ('Citroën', 'C4 Aircross', None),
    ('Citroën', 'C 15'): ('Citroën', 'C15', None),
    ('Citroën', 'C-ELYSEE'): ('Citroën', 'C-Elysée', None),
    ('Citroën', 'CL'): None, ('Citroën', 'Dss'): None, ('Citroën', 'ES'): None,
    # BMW / Audi
    ('BMW', '316 AL 328'): ('BMW', 'Serie 3', None),
    ('BMW', '13'): None, ('BMW', '18'): None, ('BMW', 'XL'): None, ('BMW', 'XS'): None,
    ('BMW', 'Serie L'): None,
    ('Audi', 'A4 L.8'): ('Audi', 'A4', '1.8'),
    ('Audi', 'A6 Y 28'): ('Audi', 'A6', None),
    ('Audi', 'AL'): ('Audi', 'A1', None),
    ('Audi', 'AS'): ('Audi', 'A5', None),
    ('Audi', 'A51.8'): None, ('Audi', 'AL 1'): None,
    # Mercedes-Benz
    ('Mercedes-Benz', 'Cllase E 320'): ('Mercedes-Benz', 'Clase E 320', None),
    ('Mercedes-Benz', '600 SLK 230'): ('Mercedes-Benz', 'SLK 230', None),
    ('Mercedes-Benz', 'M 230'): ('Mercedes-Benz', 'ML 230', None),
    ('Mercedes-Benz', 'M 320'): ('Mercedes-Benz', 'ML 320', None),
    ('Mercedes-Benz', 'Viano D'): ('Mercedes-Benz', 'Viano', 'Diésel'),
    ('Mercedes-Benz', '16'): None, ('Mercedes-Benz', '34'): None,
    # Peugeot: el diésel venía pegado al nombre
    **{('Peugeot', f'{m}D'): ('Peugeot', m, 'Diésel') for m in ['205', '206', '207', '306', '405', '406', '407', '504', '505']},
    ('Peugeot', '307 D'): ('Peugeot', '307', 'Diésel'),
    ('Peugeot', 'Boxer D'): ('Peugeot', 'Boxer', 'Diésel'),
    ('Peugeot', '30081.6'): ('Peugeot', '3008', '1.6'),
    # Otros
    ('Kia', 'Aavella'): ('Kia', 'Avella', None),
    ('Hyundai', '120'): ('Hyundai', 'i20', None),
    ('Hyundai', '130'): ('Hyundai', 'i30', None),
    ('Renault', 'RL8 D'): ('Renault', 'R18', 'Diésel'),
    ('Renault', 'RL9'): ('Renault', 'R19', None),
    ('Renault', 'Clio Lvii'): None,
    ('Scania', 'TI12'): ('Scania', 'T112', None),
    ('Scania', 'TI13'): ('Scania', 'T113', None),
    ('Scania', 'RLL2'): ('Scania', 'R112', None),
    ('Scania', 'RLL3'): ('Scania', 'R113', None),
    ('Scania', 'KLL3'): ('Scania', 'K113', None),
    ('Scania', 'Micro KLL2'): ('Scania', 'K112', None),
    ('Scania', 'Llll'): None,
    ('Volvo', 'S70 L0V'): ('Volvo', 'S70', None),
    ('Volvo', 'V70 L0V'): ('Volvo', 'V70', None),
    ('Volvo', 'FH 12380'): ('Volvo', 'FH12 380', None),
    ('Volvo', 'NH 12380'): ('Volvo', 'NH12 380', None),
    ('Volvo', 'NH 12420'): ('Volvo', 'NH12 420', None),
    ('Volvo', 'NL 12320'): ('Volvo', 'NL12 320', None),
    ('Volvo', 'NL 12360'): ('Volvo', 'NL12 360', None),
    ('Volvo', 'NL 12410'): ('Volvo', 'NL12 410', None),
    ('Toyota', 'Rav 4'): ('Toyota', 'RAV4', None),
    ('Toyota', 'Hilux D'): ('Toyota', 'Hilux', 'Diésel 2.8'),
    ('Land Rover', 'Discovery V81'): ('Land Rover', 'Discovery', 'V8'),
    ('Seat', 'Inca D'): ('Seat', 'Inca', 'Diésel'),
    ('Porsche', 'Boxter'): ('Porsche', 'Boxster', None),
    ('Porsche', 'GTI'): None, ('Porsche', 'Modelos Anteriores A 1997'): None,
}

# Marcas que casi no circulan en Argentina.
SACAR_MARCAS = {'Datsun', 'Saab', 'Rover'}

# Un renglón del catálogo con varios Renault juntos.
SEPARAR = {('Renault', 'R4-6-9-LL-12-18-19-21'): ['R4', 'R6', 'R9', 'R11', 'R12', 'R18', 'R19', 'R21']}

# El catálogo trae medidas de camioneta grande para el Renegade nafta (fila corrida en el PDF).
CORREGIR_MEDIDAS = {('Jeep', 'Renegade', ''): '12x65|12x70'}

N_CHICO, N_MEDIANO, DIESEL, PICKUP = '12x45|12x55', '12x65|12x70', '12x75|12x80', '12x90 alta'
AGREGAR = [
    ('Fiat', 'Cronos', '', N_MEDIANO), ('Fiat', 'Argo', '', N_MEDIANO), ('Fiat', 'Mobi', '', N_CHICO),
    ('Fiat', 'Pulse', '', N_MEDIANO), ('Fiat', 'Fastback', '', N_MEDIANO),
    ('Fiat', 'Toro', 'Nafta', N_MEDIANO), ('Fiat', 'Toro', 'Diésel', DIESEL),
    ('Fiat', 'Uno Way', '', N_CHICO), ('Fiat', 'Grand Siena', '', N_MEDIANO),
    ('Fiat', 'Titano', 'Diésel', PICKUP),
    ('Chevrolet', 'Joy', '', N_MEDIANO), ('Chevrolet', 'Onix Plus', '', N_MEDIANO),
    ('Chevrolet', 'Equinox', '', DIESEL),
    ('Volkswagen', 'Gol Trend', '', N_MEDIANO), ('Volkswagen', 'T-Cross', '', N_MEDIANO),
    ('Volkswagen', 'Nivus', '', N_MEDIANO), ('Volkswagen', 'Virtus', '', N_MEDIANO),
    ('Volkswagen', 'Taos', '', '12x70|12x80'),
    ('Toyota', 'Etios', '', N_CHICO), ('Toyota', 'Yaris', '', N_CHICO),
    ('Toyota', 'Corolla Cross', '', N_MEDIANO), ('Toyota', 'Hiace', 'Diésel', PICKUP),
    ('Ford', 'Territory', '', N_MEDIANO), ('Ford', 'Maverick', '', DIESEL),
    ('Ford', 'Bronco Sport', '', DIESEL),
    ('Renault', 'Kwid', '', N_CHICO), ('Renault', 'Stepway', '', N_MEDIANO),
    ('Renault', 'Captur', '', N_MEDIANO), ('Renault', 'Kardian', '', N_MEDIANO),
    ('Renault', 'Alaskan', 'Diésel', PICKUP),
    ('Peugeot', '301', '', N_MEDIANO),
    ('Citroën', 'C3 Aircross', '', N_MEDIANO), ('Citroën', 'C4 Cactus', '', N_MEDIANO),
    ('Nissan', 'March', '', N_CHICO), ('Nissan', 'Versa', '', N_CHICO),
    ('Nissan', 'Kicks', '', N_CHICO), ('Nissan', 'Frontier', 'Diésel', PICKUP),
    ('Honda', 'City', '', N_CHICO), ('Honda', 'WR-V', '', N_CHICO), ('Honda', 'CR-V', '', N_MEDIANO),
    ('Hyundai', 'HB20', '', N_CHICO), ('Hyundai', 'Creta', '', N_MEDIANO), ('Hyundai', 'i10', '', '12x45'),
    ('Kia', 'Rio', '', N_CHICO),
    ('Jeep', 'Compass', 'Diésel', DIESEL), ('Jeep', 'Commander', 'Nafta', N_MEDIANO),
    ('Jeep', 'Commander', 'Diésel', DIESEL),
]


def main():
    shutil.copy(RUTA, RUTA.replace('.csv', '.antes.csv'))
    filas = list(csv.DictReader(open(RUTA, encoding='utf-8-sig')))
    campos = list(filas[0].keys())
    salida: 'OrderedDict[tuple, dict]' = OrderedDict()
    borradas = 0

    def poner(f):
        clave = (f['marca_auto'], f['modelo'], f['anio_desde'], f['anio_hasta'], f['motor'])
        if clave in salida:  # dos filas que quedaron iguales: se juntan las medidas
            previas = salida[clave]['medidas'].split('|')
            nuevas = [m for m in f['medidas'].split('|') if m not in previas]
            salida[clave]['medidas'] = '|'.join(previas + nuevas)
        else:
            salida[clave] = f

    for f in filas:
        clave = (f['marca_auto'], f['modelo'])
        if f['marca_auto'] in SACAR_MARCAS or (clave in RENOMBRAR and RENOMBRAR[clave] is None):
            borradas += 1
            continue
        if clave in SEPARAR:
            for m in SEPARAR[clave]:
                poner({**f, 'modelo': m})
            continue
        if clave in RENOMBRAR:
            marca, modelo, motor = RENOMBRAR[clave]
            f = {**f, 'marca_auto': marca, 'modelo': modelo}
            if motor is not None:
                f['motor'] = motor
        m = CORREGIR_MEDIDAS.get((f['marca_auto'], f['modelo'], f['motor'].strip()))
        if m:
            f['medidas'] = m
            f['revisar'] = 'medida corregida a mano'
        poner(f)

    existentes = {(k[0], k[1], k[4]) for k in salida}
    agregadas = 0
    for marca, modelo, motor, medidas in AGREGAR:
        if (marca, modelo, motor) in existentes:
            continue
        poner({c: '' for c in campos} | {
            'marca_auto': marca, 'modelo': modelo, 'motor': motor, 'medidas': medidas,
            'fuente': CONFIRMAR, 'revisar': 'si',
        })
        agregadas += 1

    filas_out = sorted(salida.values(), key=lambda f: (f['marca_auto'], f['modelo'], f['motor']))
    with open(RUTA, 'w', encoding='utf-8-sig', newline='') as a:
        w = csv.DictWriter(a, fieldnames=campos)
        w.writeheader()
        w.writerows(filas_out)
    print(f'antes {len(filas)} · borradas {borradas} · agregadas {agregadas} · ahora {len(filas_out)}')


if __name__ == '__main__':
    main()
