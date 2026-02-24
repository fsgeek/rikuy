"""CLI for paper-review."""

from __future__ import annotations

from pathlib import Path

import click

from rikuy.config import load_config


@click.group()
@click.option(
    "--config", "-c",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to YAML config file.",
)
@click.pass_context
def main(ctx, config):
    """Rikuy — academic paper review pipeline."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config


@main.command()
@click.option("--judge", "-j", multiple=True, help="Run only specific judge(s).")
@click.option("--document", "-d", type=click.Path(path_type=Path), default=None,
              help="Override document path from config.")
@click.option("--model", "-m", type=str, default=None,
              help="Override model from config.")
@click.option("--dry-run", is_flag=True, help="Show prompts without making API calls.")
@click.pass_context
def review(ctx, judge, document, model, dry_run):
    """Run the review pipeline."""
    config_path = ctx.obj.get("config_path")

    if config_path:
        config = load_config(config_path)
    else:
        # Minimal config from CLI args
        from rikuy.config import ReviewConfig, DocumentConfig, ModelConfig, OutputConfig
        config = ReviewConfig()

    # Override from CLI
    if document:
        config.document.path = str(document)
    if model:
        config.models.default = model
    if judge:
        config.judges = [{"name": j} for j in judge]

    if not config.document.path:
        click.echo("ERROR: No document specified. Use --document or set in config.", err=True)
        raise SystemExit(1)

    if not config.judges:
        # Default judges
        config.judges = [
            {"name": "adversarial"},
            {"name": "redundancy"},
            {"name": "conciseness"},
            {"name": "copy_editor"},
            {"name": "narrative"},
        ]

    from rikuy.pipeline.runner import run_pipeline
    run_pipeline(config, dry_run=dry_run)


@main.command()
@click.option("--file", "-f", "jsonl_file", type=click.Path(exists=True, path_type=Path),
              default=None, help="Specific JSONL file to render.")
@click.option("--output", "-o", type=click.Path(path_type=Path), default=None,
              help="Write markdown to file instead of stdout.")
@click.option("--dir", "-d", "review_dir", type=click.Path(exists=True, path_type=Path),
              default=None, help="Reviews directory (default: ./reviews).")
@click.pass_context
def show(ctx, jsonl_file, output, review_dir):
    """Render a review as readable markdown."""
    from rikuy.pipeline.report import jsonl_to_markdown

    if jsonl_file is None:
        # Find the latest JSONL in the reviews directory
        if review_dir is None:
            # Try config first
            config_path = ctx.obj.get("config_path")
            if config_path:
                config = load_config(config_path)
                review_dir = Path(config.output.directory)
            else:
                review_dir = Path("./reviews")

        if not review_dir.exists():
            click.echo(f"ERROR: Reviews directory not found: {review_dir}", err=True)
            raise SystemExit(1)

        jsonl_files = sorted(review_dir.glob("review_*.jsonl"))
        if not jsonl_files:
            click.echo(f"ERROR: No review files found in {review_dir}", err=True)
            raise SystemExit(1)

        jsonl_file = jsonl_files[-1]  # latest by filename (timestamp-sorted)
        click.echo(f"Showing: {jsonl_file.name}", err=True)

    markdown = jsonl_to_markdown(jsonl_file)

    if output:
        output.write_text(markdown)
        click.echo(f"Written to: {output}", err=True)
    else:
        click.echo(markdown)


@main.command("list")
@click.option("--judges", is_flag=True, help="List available judges.")
@click.option("--personas", is_flag=True, help="List available personas.")
def list_items(judges, personas):
    """List available judges or personas."""
    if judges or (not judges and not personas):
        from rikuy.judges.registry import list_judges
        click.echo("Available judges:")
        for name in list_judges():
            click.echo(f"  {name}")

    if personas:
        from rikuy.personas.loader import list_personas
        click.echo("Available personas:")
        for name in list_personas():
            click.echo(f"  {name}")


if __name__ == "__main__":
    main()
