"""The screen of horkos backup auto, as lines: the warning first when there is one, then whether
automatic backups are on, how often, where, how they're encrypted and kept, the last backup, the
next, what's kept and whether the server's scheduler runs. The words for how often and when are
here too, for horkos backup auto run."""

from datetime import datetime, timedelta

from horkos.backups.automatic.checks import Place
from horkos.backups.automatic.status import AutoStatus
from horkos.ledger.commands.stats import file_size
from horkos.state.refusal import ago


def every_words(every: str, at: str | None) -> str:
    """every 6 hours, every day at 03:30, every 7 days."""
    count, unit = int(every[:-1]), "day" if every.endswith("d") else "hour"
    words = f"every {unit}" if count == 1 else f"every {count} {unit}s"
    return f"{words} at {at}" if at else words


def keep_words(keep_last: int, keep_days: int | None) -> str:
    days = f", and every one from the last {keep_days} days" if keep_days else ""
    return f"Keeping the newest {keep_last}{days}."


def due_words(due: datetime, now: datetime) -> str:
    """now, in 40 minutes, today at 15:30, tomorrow at 03:30, or 2026-12-20 at 03:30: local."""
    if due <= now:
        return "now, at the next check"
    if due - now < timedelta(hours=1):
        return f"in {max(1, int((due - now).total_seconds() // 60))} minutes"
    local, today = due.astimezone(), now.astimezone().date()
    days = {today: "today", today + timedelta(days=1): "tomorrow"}
    return f"{days.get(local.date(), f'{local:%Y-%m-%d}')} at {local:%H:%M}"


def disk_words(place: Place) -> str:
    """Which disk the folder is on. A folder you named that's missing, as an unplugged disk's is,
    is on no disk: its empty mount point on the system disk says nothing about the backups."""
    if place.named and not place.folder.is_dir():
        return "not there now"
    return "the same disk as the state folder" if place.same_disk else "another disk"


def screen(found: AutoStatus, now: datetime) -> list[str]:
    """The status, as lines: the warning first, when there is one."""
    auto, place = found.auto, found.place
    lines = [found.problem] if found.problem else []
    if not auto.enabled:
        lines.append("Automatic backups: off. Turn them on with horkos backup auto enable.")
    else:
        disk = disk_words(place)
        lines.append(f"Automatic backups: on, {every_words(auto.every, auto.at)}, in "
                     f"{place.folder} ({disk})")  # fmt: skip
        lines.append(f"{found.encryption} {keep_words(auto.keep_last, auto.keep_days)}")
        if disk.startswith("the same"):
            lines.append("These backups won't survive that disk failing: set "
                         "backups.automatic.folder to a folder on another disk.")  # fmt: skip
    lines.append("")
    success = found.status.last_success
    if success is None:
        lines.append(f"{'Last backup:':<15}none yet")
    else:
        events = "? events" if success.events is None else f"{success.events:,} events"
        lines.append(f"{'Last backup:':<15}{ago(now - success.time)}, {events}, "
                     f"{file_size(success.size)}, verified")  # fmt: skip
    if found.next_due is not None:
        lines.append(f"{'Next backup:':<15}{due_words(found.next_due, now)}")
    total = sum(each.size for each in found.kept)
    plural = "" if len(found.kept) == 1 else "s"
    lines.append(
        f"{'Kept:':<15}{len(found.kept)} automatic backup{plural}, {file_size(total)} in all"
    )
    if auto.enabled:
        lines.append(f"{'Scheduler:':<15}{SCHEDULER[found.scheduler]}")
    return lines


SCHEDULER = {
    "running": "running in the server",
    "restart": "the server started before horkos.yaml changed: restart it (horkos stop, then "
    "horkos serve) to use the new settings",
    "stopped": "the server isn't running, so none is made until it is, or until the OS "
    "scheduler runs horkos backup auto run --if-due",
}
