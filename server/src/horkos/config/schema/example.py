"""The full example of horkos.yaml: every key set. The reference page ends with it, and the
config tests use it as their full config, so one test proves it valid for both."""

from typing import Any


def full_example() -> dict[str, Any]:
    """A config that sets every key, as the plain data its YAML loads to. A fresh copy each call."""
    return {
        "version": 2,
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "repos": [
            {
                "id": "shop",
                "path": "~/src/acme-commerce",
                "github": "acme/commerce",
                "remote": "origin",
                "push_branch": "main",
                "review": "by-hash",
            },
            {
                "id": "infra",
                "path": "~/src/acme-infra",
                "github": "acme/infra",
                "remote": "upstream",
                "push_branch": "develop",
                "review": "by-hash",
            },
            {
                "id": "dotfiles",
                "path": "~/src/team-dotfiles",
                "github": "acme/team-dotfiles",
                "remote": "origin",
                "push_branch": "main",
                "review": "plain",
            },
        ],
        "paths": {"state": "~/horkos-state/acme"},
        "server": {
            "host": "::1",
            "port": 9000,
            "socket": "~/horkos-state/acme/room.sock",
            "tls": {
                "cert": "~/horkos-state/acme/tls/cert.pem",
                "key": "~/horkos-state/acme/tls/key.pem",
            },
            "allowed_hosts": ["room.example.org"],
            "allowed_origins": ["https://room.example.org"],
            "trusted_proxies": ["127.0.0.1", "::1"],
            "trust_socket_proxy": True,
            "max_request_bytes": 2097152,
            "shutdown_timeout": 20,
            "session_idle_hours": 8,
        },
        "logging": {
            "level": "info",
            "console_level": "warning",
            "levels": {"horkos.engines": "debug", "aiohttp": "warning"},
            "file": True,
            "max_file_mb": 10,
            "max_total_mb": 100,
            "keep_days": 14,
        },
        "backups": {
            "destination": "/mnt/backup-disk/horkos",
            "encrypt_to": ["age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p"],
            "automatic": {
                "enabled": True,
                "every": "1d",
                "at": "03:30",
                "folder": "/mnt/backup-disk/horkos",
                "keep_last": 7,
                "keep_days": 30,
                "encrypt": "keys",
                "with_logs": False,
            },
        },
        "rooms": {
            "id_prefix": "R",
            "default_title": "Room {number}, opened {date}",
            "title_max_chars": 80,
            "reason_max_chars": 500,
            "max_active": 2,
            "start_with_one": True,
            "reason_required": ["pause", "end"],
        },
        "agents": [
            {
                "id": "lead",
                "name": "Lead",
                "role": "roles/lead.md",
                "coordinator": True,
                "preset": "deep",
                "model": "opus",
                "effort": "max",
            },
            {
                "id": "builder",
                "name": "Builder",
                "role": "roles/builder.md",
                "coordinator": False,
                "preset": "fast",
                "model": "haiku",
                "effort": "medium",
            },
            {
                "id": "reviewer",
                "name": "Reviewer",
                "role": "roles/reviewer.md",
                "coordinator": False,
                "preset": "careful",
                "model": "claude-new-1",
                "effort": "medium",
            },
        ],
        "engine": {"kind": "claude-code", "auth": "api-key", "runtime": "docker"},
        "models": {
            "default": {"preset": "balanced", "model": "sonnet", "effort": "medium"},
            "presets": {"careful": {"model": "opus", "effort": "xhigh"}},
            "roles": {"reviewer": {"preset": "careful", "model": "opus", "effort": "high"}},
            "extra_models": [{"name": "claude-new-1", "efforts": ["low", "medium", "high"]}],
        },
    }
