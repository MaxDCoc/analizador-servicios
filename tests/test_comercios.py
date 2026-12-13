import pytest

from servicios.lectores.base import servicio_por_comercio
from servicios.modelo import Categoria


@pytest.mark.parametrize("descripcion,esperado", [
    ("Google One", (Categoria.ALMACENAMIENTO, "Google One")),
    ("GOOGLE *Google One", (Categoria.ALMACENAMIENTO, "Google One")),
    ("GOOGLE *YouTube Premium", (Categoria.STREAMING, "YouTube Premium")),
    ("YouTube", (Categoria.STREAMING, "YouTube Premium")),
    ("Netflix", (Categoria.STREAMING, "Netflix")),
    # una compra en Google Play no es Google One
    ("GOOGLE *Yu Gi Oh Maste", None),
    ("GOOGLE *ELSA Speak Eng", None),
    ("Pedidosya*Propina", None),
])
def test_servicio_por_comercio(descripcion, esperado):
    s = servicio_por_comercio(descripcion)
    assert (None if s is None else (s.categoria, s.proveedor)) == esperado
