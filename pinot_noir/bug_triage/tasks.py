"""Background task that keeps the bug triage page in sync via startriage."""

import asyncio
import io
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from unittest import mock

import aiohttp
import startriage.report as startriage_report
import startriage.sources.launchpad.triage as startriage_launchpad
from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone
from django_tasks import task
from django_tasks_db.models import DBTaskResult
from launchpadlib.credentials import Credentials
from launchpadlib.launchpad import Launchpad
from startriage.ai import (
    AITriageBatch,
    Pipeline,
    Provider,
    build_provider,
    triage_bugs,
    work_items_from_tasks,
)
from startriage.ai.checks import URLChecker
from startriage.ai.pipeline import phase_totals
from startriage.ai.results import to_item_analysis
from startriage.ai.run import scratch_dir, team_members
from startriage.ai.tools import ReadOnlyHTTP, ToolContext, build_tools, debian, enabled_tool_names
from startriage.analysis import AIRun, PhaseCost
from startriage.config import StarTriageConfig
from startriage.output import OutputConfig, OutputFormat
from startriage.source import TaskFilterOptions
from startriage.sources.launchpad.triage import LaunchpadTriage
from startriage.triage import build_filter

from pinot_noir.bug_triage.apps import PAGE_SLUG
from pinot_noir.bug_triage.models import (
    StartriageAISettings,
    StartriageTeam,
    TriageReport,
    TriageSettings,
)
from pinot_noir.bug_triage.sync import build_config, markdown_filename
from pinot_noir.data_manager.models import UserTokens
from pinot_noir.pages.models import PageMetadata

# startriage connects to Launchpad through a module-level function; it is
# swapped for the duration of a fetch, so only one fetch may run at a time.
_launchpad_patch_lock = threading.Lock()


@contextmanager
def _launchpad_credentials(lp_token: str):
    """Make startriage log into Launchpad with *lp_token* instead of its own credential file.

    startriage only reads ``lp_credentials_file`` for its own OAuth consumer and
    discards credentials of any other consumer, so the stored Pinot Noir token
    is handed over as a ready Launchpad object instead.
    """

    def connect_launchpad(*_args, **_kwargs) -> Launchpad:
        return Launchpad(
            Credentials.from_string(lp_token),
            None,
            None,
            service_root="production",
            version="devel",
        )

    with (
        _launchpad_patch_lock,
        mock.patch.object(startriage_launchpad, "connect_launchpad", connect_launchpad),
    ):
        yield


async def _run_ai(
    config: StarTriageConfig, result: LaunchpadTriage, provider: Provider
) -> AITriageBatch | None:
    """Run startriage's AI pipeline over the triage table, like ``triage --ai``.

    This mirrors startriage's ``analyze_triage_results`` without its terminal
    progress display. Skill feedback stays in the outcomes instead of being
    written to startriage's feedback log file on the server.
    """
    all_tasks = [*result.tasks.tasks, *result.tasks.expire_level1, *result.tasks.expire_level2]
    items = await asyncio.to_thread(work_items_from_tasks, all_tasks)
    if not items:
        return None
    lp = result.tasks.lp
    team = await asyncio.to_thread(team_members, lp, result.team_config.lp_team)
    window = (result.filter.start, result.filter.end)
    tool_names = enabled_tool_names(config.ai)
    github_token = config.general.github_token
    async with aiohttp.ClientSession() as http_session:
        http = ReadOnlyHTTP(
            http_session,
            allowed_posts=debian.ALLOWED_POSTS,
            # Sent to api.github.com only, for higher search limits.
            credentials=(
                {"api.github.com": {"Authorization": f"Bearer {github_token}"}}
                if github_token and "github_search" in tool_names
                else None
            ),
        )
        with scratch_dir() as workdir:
            tools = build_tools(ToolContext(lp=lp, http=http, workdir=workdir), tool_names)
            pipeline = Pipeline(
                provider=provider,
                tools={tool.name: tool for tool in tools},
                lp=lp,
                http=http,
                team=team,
                team_config=result.team_config,
                window=window,
                urls=URLChecker(http if "verify_url" in tool_names else None),
                feedback=config.ai.suggest_improvements,
                model=config.ai.model or provider.model,
                working_directory=workdir,
            )
            outcomes = await triage_bugs(pipeline, [item.payload for item in items])

    analyses = [
        to_item_analysis(outcome, item, discuss_tag=result.team_config.lp_discuss_tag)
        for outcome, item in zip(outcomes, items, strict=True)
    ]
    totals = {
        name: PhaseCost(sessions=s, input_tokens=i, output_tokens=o)
        for name, (s, i, o) in phase_totals(outcomes).items()
    }
    run = AIRun(
        model=config.ai.model or provider.model,
        tools=tool_names,
        items=analyses,
        totals=totals,
    )
    return AITriageBatch(run=run, outcomes=outcomes)


@dataclass
class FetchedTriage:
    # startriage's self-contained interactive HTML report, including AI analysis.
    html: str = ""
    failed: list[str] = field(default_factory=list)
    # startriage's full triage Markdown, with any AI report appended.
    markdown: str = ""


async def _fetch_report(
    config: StarTriageConfig,
    opts: TaskFilterOptions,
    ai_provider: Provider | None = None,
) -> FetchedTriage:
    """Fetch and render ``startriage triage --html --markdown FILE [--ai]``.

    As in startriage's CLI, all sources are gathered before optional AI analysis;
    both HTML and Markdown are then rendered with the resulting AI data.
    """
    markdown_name = markdown_filename(opts)
    html_name = markdown_name.removesuffix(".md") + ".html"
    with tempfile.TemporaryDirectory(prefix="pinot-noir-triage-") as directory:
        html_path = Path(directory) / html_name
        markdown_path = Path(directory) / markdown_name
        output = OutputConfig(
            fmt=OutputFormat.JSON,
            out=io.StringIO(),
            open_in_browser=False,
            terminal_links=False,
            html_path=html_path,
            markdown_path=markdown_path,
        )
        results = await startriage_report.gather_triage(config, opts, output)
        launchpad = results.get("launchpad")
        batch = None
        if (
            ai_provider is not None
            and isinstance(launchpad, LaunchpadTriage)
            and launchpad.error is None
        ):
            batch = await _run_ai(config, launchpad, ai_provider)
        await startriage_report.emit_triage_outputs(
            results,
            opts,
            output,
            ai_run=batch.run if batch is not None else None,
            ai_markdown=batch.to_markdown() if batch is not None else None,
        )
        html = html_path.read_text(encoding="utf-8")
        markdown = markdown_path.read_text(encoding="utf-8")

    failed = sorted(name for name, result in results.items() if result.error is not None)
    return FetchedTriage(html=html, failed=failed, markdown=markdown)


def _default_triage_day(today: date) -> str | None:
    """Triage the current day, or the previous Friday on weekends (startriage has none)."""
    return "friday" if today.weekday() in (5, 6) else None


@task()
def refresh_bug_triage(
    username: str,
    team: str | None = None,
    triage_day: str | None = None,
    ai: bool | None = None,
) -> None:
    """Create or replace that date's report with startriage's daily triage results.

    *team* is a StartriageTeam name; by default the default (or only) team is
    used. *triage_day* is a day name as for ``startriage triage <day>``.
    Launchpad is queried with *username*'s Launchpad token, GitHub with their
    GitHub token if set.

    *ai* runs startriage's AI analysis (``triage --ai``) over the Launchpad
    bugs; by default it runs when enabled in StartriageAISettings.
    """

    DBTaskResult.objects.filter(
        task_path=refresh_bug_triage.module_path,
        status="READY",
        run_after__lte=timezone.now(),
    ).delete()

    user = User.objects.get(username=username)
    tokens = UserTokens.objects.filter(user=user).first()
    if tokens is None or not tokens.lp_token:
        raise ObjectDoesNotExist(f"No Launchpad token configured for user '{username}'.")

    teams = list(StartriageTeam.objects.all())
    default_team = next((t.name for t in teams if t.is_default), None)
    ai_settings = StartriageAISettings.objects.first()
    if ai is None:
        ai = ai_settings is not None and ai_settings.enabled
    if ai and ai_settings is None:
        raise ObjectDoesNotExist("AI analysis requested, but no Startriage AI Settings exist.")
    ai_config = (
        ai_settings.to_ai_config(tokens.copilot_token, tokens.openrouter_api_key)
        if ai_settings is not None
        else None
    )
    config = build_config(
        {t.name: t.to_team_config() for t in teams},
        default_team=default_team,
        github_token=tokens.github_token,
        ai=ai_config,
    )
    # Validates the AI provider and credentials before fetching anything.
    ai_provider = build_provider(config.ai) if ai and ai_settings is not None else None

    if triage_day is None:
        triage_day = _default_triage_day(timezone.localdate())
    opts = build_filter(config, team=team, triage_day=triage_day)

    with _launchpad_credentials(tokens.lp_token):
        fetched = asyncio.run(_fetch_report(config, opts, ai_provider))

    if len(fetched.failed) == len(opts.sources):
        raise RuntimeError(f"All startriage sources failed: {', '.join(fetched.failed)}")

    # One report per triage date; refreshing that date replaces its contents.
    with transaction.atomic():
        TriageReport.objects.update_or_create(
            start__date=opts.start.date(),
            defaults={
                "team": opts.team,
                "start": opts.start,
                "end": opts.end,
                "failed_sources": fetched.failed,
                "html": fetched.html,
                "markdown": fetched.markdown,
                "markdown_filename": markdown_filename(opts),
            },
        )
        TriageSettings.current().prune_reports()

    PageMetadata.touch(PAGE_SLUG)
