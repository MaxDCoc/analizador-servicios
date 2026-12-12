"""Registro de lectores. Sumar un proveedor = agregar su lector a esta lista."""

from servicios.lectores.base import Lector
from servicios.lectores.json_comun import LectorJsonComun

LECTORES: list[Lector] = [LectorJsonComun()]
