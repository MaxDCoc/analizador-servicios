"""Registro de lectores. Sumar un proveedor = agregar su lector a esta lista."""

from servicios.lectores.aguas_corrientes import LectorAguasCorrientes
from servicios.lectores.arq import LectorTarjetaArq
from servicios.lectores.base import Lector
from servicios.lectores.brubank import LectorCuentaBrubank, LectorTarjetaBrubank
from servicios.lectores.json_comun import LectorJsonComun
from servicios.lectores.mercado_pago import LectorMercadoPago
from servicios.lectores.secheep import LectorSecheep
from servicios.lectores.tarjeta_mp import LectorTarjetaMercadoPago

LECTORES: list[Lector] = [LectorJsonComun(), LectorSecheep(), LectorAguasCorrientes(), LectorMercadoPago(),
                          LectorTarjetaMercadoPago(), LectorTarjetaArq(), LectorCuentaBrubank(), LectorTarjetaBrubank()]
