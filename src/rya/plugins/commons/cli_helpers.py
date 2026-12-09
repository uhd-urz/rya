import warnings
from functools import wraps
from typing import Callable, Optional

import click
import typer
from rich_click.patch import patch_typer
from typer.models import CommandFunctionType

from ._names import TyperArgs
from ...config import AppConfig
from ...kernel import detected_click_feedback
from ...loggers import get_logger

if TyperArgs().rich_markup_mode == "rich-click":
    with warnings.catch_warnings(action="ignore", category=RuntimeWarning):
        patch_typer()

logger = get_logger()


class Typer(typer.Typer):
    _cli_help_callbacks: list[Callable] = []
    _cli_help_result_callbacks: list[Callable] = []

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.commands_skip_cli_startup: list[str] = []  # type: ignore[annotation-unchecked]
        self.no_arg_command: Optional[Callable] = None  # type: ignore[annotation-unchecked]

    @staticmethod
    def _preload_ctx_feedback(ctx: typer.Context | click.Context) -> None:
        commands: list[str] = []
        if ctx.command.name:
            while ctx.parent:
                if ctx.command.name is None:
                    raise RuntimeError(
                        "Command name (ctx.command.name) is detected as None of "
                        f"parent context '{ctx.parent}'. This is an "
                        f"unexpected behavior."
                    )
                commands.insert(0, ctx.command.name)
                ctx = ctx.parent
        detected_click_feedback.command_names = " ".join(commands)
        detected_click_feedback.context = ctx

    @classmethod
    def add_cli_help_callback(cls, callback: Callable) -> None:
        if not callable(callback):
            raise TypeError(f"Given callback '{callback}' must be a callable.")
        cls._cli_help_callbacks.append(callback)

    @classmethod
    def add_cli_help_result_callback(cls, callback: Callable) -> None:
        if not callable(callback):
            raise TypeError(f"Given callback '{callback}' must be a callable.")
        cls._cli_help_result_callbacks.append(callback)

    @classmethod
    def get_cli_help_callbacks(cls) -> list[Callable]:
        return cls._cli_help_callbacks

    @classmethod
    def get_cli_help_result_callbacks(cls) -> list[Callable]:
        return cls._cli_help_result_callbacks

    def command(
            self,
            *args,
            skip_cli_startup: bool = False,
            skip_config_validation: bool = False,
            **kwargs,
    ) -> Callable[[CommandFunctionType], CommandFunctionType]:
        if skip_cli_startup is True:
            try:
                self.commands_skip_cli_startup.append(kwargs["name"])
            except KeyError as e:
                raise ValueError(
                    "If 'skip_cli_startup' is True, 'name' must be provided."
                ) from e
        original_decorator = super().command(*args, **kwargs)

        def custom_decorator(func):
            @wraps(func)
            def wrapper(*wrapper_args, **wrapper_kwargs):
                ctx = click.get_current_context()
                self._preload_ctx_feedback(ctx)
                if not skip_config_validation:
                    if AppConfig.validated.__class__.__name__.startswith("Incomplete"):
                        AppConfig.validate()
                    else:
                        try:
                            plugins_model = AppConfig.validated.plugins
                        except AttributeError:
                            is_plugin_model_incomplete = True
                        else:
                            is_plugin_model_incomplete = plugins_model.__class__.__name__.startswith(
                                "Incomplete"
                            )
                        if is_plugin_model_incomplete:
                            AppConfig.validate()
                return func(*wrapper_args, **wrapper_kwargs)

            return original_decorator(wrapper)

        return custom_decorator
