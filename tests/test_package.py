"""Testes básicos de integridade do pacote."""


def test_package_can_be_imported() -> None:
    """Confirma que o pacote principal está disponível para importação."""
    import pca_cooperativas

    assert pca_cooperativas.__version__ == "0.1.0"

