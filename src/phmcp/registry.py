"""Loads commands.yaml - the single source for CLI subcommands and MCP tools."""
from __future__ import annotations

import importlib
from functools import lru_cache
from importlib.resources import files

import yaml


@lru_cache
def commands() -> list[dict]:
    return yaml.safe_load(files("phmcp").joinpath("commands.yaml").read_text())["commands"]


@lru_cache
def processes() -> dict:
    return yaml.safe_load(files("phmcp").joinpath("processes.yaml").read_text())


def handler(cmd: dict):
    mod, fn = cmd["handler"].split(":")
    return getattr(importlib.import_module(mod), fn)


def tool_name(cmd: dict) -> str:
    return cmd["name"].replace(".", "_")
