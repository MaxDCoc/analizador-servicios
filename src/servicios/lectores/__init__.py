"""Registro de lectores. Sumar un proveedor = agregar su lector a esta lista."""

from servicios.lectores.base import Lector
from servicios.lectores.json_comun import LectorJsonComun
from servicios.lectores.secheep import LectorSecheep

LECTORES: list[Lector] = [LectorJsonComun(), LectorSecheep()]
