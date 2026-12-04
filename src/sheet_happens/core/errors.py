class UserError(Exception):
    """Mensagem segura para mostrar na interface."""


class AmbiguousApartment(UserError):
    def __init__(self, reference: str, options: list[str]):
        self.options = options
        super().__init__(
            f'"{reference}" pode indicar mais de um imóvel. '
            f'Você quis dizer {", ".join(options)}? Digite o número completo '
            'ou escreva, por exemplo, "o terceiro".'
        )
