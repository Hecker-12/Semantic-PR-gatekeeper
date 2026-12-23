"""Typer CLI entrypoint for Gatekeeper."""

import typer

app = typer.Typer(help="Semantic PR Risk & Architecture Gatekeeper.")


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Run the Gatekeeper CLI."""
    if ctx.invoked_subcommand is None:
        typer.echo("Gatekeeper ready")
