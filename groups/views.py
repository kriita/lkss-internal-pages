from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from groups.services import build_positions_overview


def positions_view(request: HttpRequest) -> HttpResponse:
    """Display choir organs, roles, current holders, and vacant positions."""
    filter_mode = request.GET.get("filter", "alla").strip()
    if filter_mode not in {"alla", "vakanta"}:
        filter_mode = "alla"

    overview = build_positions_overview(only_vacant=(filter_mode == "vakanta"))
    context = {
        **overview,
        "filter_mode": filter_mode,
    }
    if request.htmx:
        return render(request, "groups/partials/positions_list.html", context)
    return render(request, "groups/positions.html", context)
