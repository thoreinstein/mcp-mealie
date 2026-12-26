"""Tests for MCP server setup."""

import json
import uuid
from importlib.metadata import version
from unittest.mock import MagicMock, patch

import httpx
import pytest

from mealie_mcp import main
from mealie_mcp.client import MealieError
from mealie_mcp.server import (
    create_timeline_event,
    create_tool,
    delete_timeline_event,
    get_server_version,
    get_tool,
    list_timeline_events,
    list_tools,
    mcp,
    set_recipe_categories,
    set_recipe_image_from_url,
    set_recipe_ingredients,
    set_recipe_instructions,
    set_recipe_notes,
    set_recipe_tags,
    set_tools_on_hand,
    update_timeline_event,
    update_tool,
)


class TestServerCreation:
    def test_server_exists(self):
        assert mcp is not None

    def test_server_name(self):
        assert mcp.name == "mcp-mealie"


class TestGetServerVersion:
    def test_returns_installed_version(self):
        assert get_server_version() == version("mcp-mealie")


class TestRegisteredTools:
    EXPECTED = {
        # diagnostics
        "get_about",
        "get_server_version",
        "whoami",
        # recipes
        "list_recipes",
        "get_recipe",
        "create_recipe",
        "create_recipe_from_url",
        "update_recipe",
        "delete_recipe",
        "set_recipe_rating",
        "set_recipe_ingredients",
        "set_recipe_ingredients_parsed",
        "set_recipe_instructions",
        "set_recipe_notes",
        "set_recipe_image_from_url",
        "set_recipe_tags",
        "set_recipe_categories",
        # timeline
        "create_timeline_event",
        "list_timeline_events",
        "update_timeline_event",
        "delete_timeline_event",
        "parse_recipe_ingredients",
        # cookbooks
        "list_cookbooks",
        "get_cookbook",
        "create_cookbook",
        "update_cookbook",
        "delete_cookbook",
        # meal plans
        "list_mealplans",
        "get_mealplan",
        "create_mealplan",
        "update_mealplan",
        "delete_mealplan",
        # meal plan rules
        "list_mealplan_rules",
        "get_mealplan_rule",
        "create_mealplan_rule",
        "update_mealplan_rule",
        "delete_mealplan_rule",
        # shopping lists
        "list_shopping_lists",
        "get_shopping_list",
        "create_shopping_list",
        "update_shopping_list",
        "delete_shopping_list",
        "add_recipe_to_shopping_list",
        "remove_recipe_from_shopping_list",
        # shopping items
        "list_shopping_items",
        "get_shopping_item",
        "create_shopping_item",
        "create_shopping_items_bulk",
        "update_shopping_item",
        "delete_shopping_item",
        # parser
        "parse_ingredient",
        "parse_ingredients",
        # categories
        "list_categories",
        "get_category",
        "create_category",
        "update_category",
        "delete_category",
        # tags
        "list_tags",
        "get_tag",
        "create_tag",
        "update_tag",
        "delete_tag",
        # tools
        "list_tools",
        "get_tool",
        "create_tool",
        "update_tool",
        "delete_tool",
        "set_tools_on_hand",
        # foods
        "list_foods",
        "get_food",
        "create_food",
        "update_food",
        "delete_food",
        # units
        "list_units",
        "get_unit",
        "create_unit",
        "update_unit",
        "delete_unit",
        # labels
        "list_labels",
        "get_label",
        "create_label",
        "update_label",
        "delete_label",
    }

    async def _tool_names(self) -> set[str]:
        tools = await mcp.list_tools()
        return {t.name for t in tools}

    def test_all_tools_registered(self):
        import asyncio

        names = asyncio.run(self._tool_names())
        missing = self.EXPECTED - names
        assert not missing, f"missing tools: {missing}"


@pytest.fixture
def mock_client():
    """Patch _get_client to return a MagicMock; yield the mock."""
    fake = MagicMock()
    fake.update_recipe.return_value = {"slug": "soup", "name": "Soup"}
    with patch("mealie_mcp.server._get_client", return_value=fake):
        yield fake


class TestToolOnHand:
    IDS = [str(uuid.UUID(int=n)) for n in range(1, 4)]

    @staticmethod
    def _tool(tool_id, on_hand=True):
        return {
            "id": tool_id,
            "name": "Wok",
            "slug": "wok",
            "householdsWithTool": ["family"] if on_hand else ["cabin"],
        }

    @pytest.fixture(autouse=True)
    def tools(self, mock_client):
        mock_client.household_slug.return_value = "family"
        mock_client.create_tool.side_effect = lambda body: {"id": "t", **body}
        mock_client.update_tool.side_effect = lambda tid, patch: self._tool(tid)
        mock_client.set_tool_on_hand.side_effect = lambda tid, on_hand, name="": (
            self._tool(tid, on_hand)
        )

    def test_create_on_hand(self, mock_client):
        assert create_tool("Wok", on_hand=True)["on_hand"] is True
        mock_client.create_tool.assert_called_once_with(
            {"name": "Wok", "householdsWithTool": ["family"]}
        )

    def test_create_default(self, mock_client):
        assert create_tool("Wok")["on_hand"] is False
        mock_client.create_tool.assert_called_once_with({"name": "Wok"})

    def test_update_name_only(self, mock_client):
        assert update_tool(self.IDS[0], name="Wok")["on_hand"] is True
        mock_client.update_tool.assert_called_once_with(self.IDS[0], {"name": "Wok"})
        mock_client.set_tool_on_hand.assert_not_called()

    def test_update_off_hand(self, mock_client):
        assert update_tool(self.IDS[0], on_hand=False)["on_hand"] is False
        mock_client.set_tool_on_hand.assert_called_once_with(
            self.IDS[0], False, name=""
        )

    def test_update_both(self, mock_client):
        update_tool(self.IDS[0], name="Wok", on_hand=True)
        mock_client.set_tool_on_hand.assert_called_once_with(
            self.IDS[0], True, name="Wok"
        )
        mock_client.update_tool.assert_not_called()

    def test_update_nothing_raises(self, mock_client):
        with pytest.raises(ValueError, match="no changes"):
            update_tool(self.IDS[0])

    def test_reads_report_on_hand(self, mock_client):
        mock_client.list_tools.return_value = {
            "items": [self._tool("a", True), self._tool("b", False)]
        }
        mock_client.get_tool.return_value = self._tool(self.IDS[0], True)
        assert [t["on_hand"] for t in list_tools()["items"]] == [True, False]
        assert get_tool(self.IDS[0])["on_hand"] is True

    def test_bulk_sets_each(self, mock_client):
        a, b, _ = self.IDS
        out = set_tools_on_hand(json.dumps([b, a, b]), True)
        assert [(t["id"], t["on_hand"]) for t in out] == [(b, True), (a, True)]
        assert mock_client.set_tool_on_hand.call_count == 2

    @pytest.mark.parametrize("ids", [[IDS[0], "nope"], []])
    def test_bulk_bad_input_writes_nothing(self, mock_client, ids):
        with pytest.raises(ValueError):
            set_tools_on_hand(json.dumps(ids), True)
        mock_client.set_tool_on_hand.assert_not_called()

    @pytest.mark.parametrize(
        ("error", "status"),
        [
            (MealieError("boom", status_code=500), 500),
            (httpx.ReadTimeout("boom"), None),
        ],
    )
    def test_bulk_partial_failure(self, mock_client, error, status):
        mock_client.set_tool_on_hand.side_effect = [self._tool(self.IDS[0]), error]
        with pytest.raises(MealieError) as exc:
            set_tools_on_hand(json.dumps(self.IDS), True)
        assert exc.value.status_code == status
        for part in ("1 of 3", self.IDS[1], "boom"):
            assert part in str(exc.value)
        assert mock_client.set_tool_on_hand.call_count == 2


class TestSetRecipeIngredients:
    def test_builds_patch(self, mock_client):
        set_recipe_ingredients("soup", json.dumps(["1 cup flour", "2 eggs"]))
        slug, patch_arg = mock_client.update_recipe.call_args.args
        assert slug == "soup"
        assert patch_arg == {
            "recipeIngredient": [
                {
                    "note": "1 cup flour",
                    "display": "1 cup flour",
                    "originalText": "1 cup flour",
                },
                {"note": "2 eggs", "display": "2 eggs", "originalText": "2 eggs"},
            ]
        }

    def test_rejects_empty(self, mock_client):
        with pytest.raises(ValueError, match="cannot be empty"):
            set_recipe_ingredients("soup", "[]")
        mock_client.update_recipe.assert_not_called()

    def test_rejects_non_strings(self, mock_client):
        with pytest.raises(ValueError, match="JSON array of strings"):
            set_recipe_ingredients("soup", "[1, 2]")
        mock_client.update_recipe.assert_not_called()


class TestSetRecipeInstructions:
    def test_builds_patch(self, mock_client):
        set_recipe_instructions("soup", json.dumps(["Boil water", "Add carrots"]))
        _, patch_arg = mock_client.update_recipe.call_args.args
        assert "recipeInstructions" in patch_arg
        steps = patch_arg["recipeInstructions"]
        assert len(steps) == 2
        assert [s["text"] for s in steps] == ["Boil water", "Add carrots"]
        # Each step must carry the full RecipeStep shape Mealie's PATCH
        # validator expects (a step missing id/title/summary/refs
        # caused 500 TypeError on the server).
        for step in steps:
            assert step["title"] == ""
            assert step["summary"] == ""
            assert step["ingredientReferences"] == []
            # id is a uuid4 string
            uuid.UUID(step["id"])

    def test_auto_splits_header_into_summary(self, mock_client):
        # Per-step header goes into `summary`, not `title` (which is
        # reserved for section dividers). `title` stays empty.
        set_recipe_instructions(
            "soup",
            json.dumps(["Press the tofu: Drain and wrap in a clean towel."]),
        )
        _, patch_arg = mock_client.update_recipe.call_args.args
        step = patch_arg["recipeInstructions"][0]
        assert step["title"] == ""
        assert step["summary"] == "Press the tofu"
        assert step["text"] == "Drain and wrap in a clean towel."

    def test_does_not_split_long_or_punctuated_prefix(self, mock_client):
        # "Bring..." is too long and contains a period, so the colon
        # later in the line shouldn't trigger an auto-split.
        prose = (
            "Bring a large pot of water to a rolling boil. Cook noodles "
            "until al dente: usually 4-5 minutes."
        )
        set_recipe_instructions("soup", json.dumps([prose]))
        _, patch_arg = mock_client.update_recipe.call_args.args
        step = patch_arg["recipeInstructions"][0]
        assert step["title"] == ""
        assert step["summary"] == ""
        assert step["text"] == prose

    def test_accepts_explicit_dict_form(self, mock_client):
        set_recipe_instructions(
            "soup",
            json.dumps(
                [
                    {
                        "title": "Steak section",
                        "summary": "Cook the steak",
                        "text": "Sear 3 min/side",
                    }
                ]
            ),
        )
        _, patch_arg = mock_client.update_recipe.call_args.args
        step = patch_arg["recipeInstructions"][0]
        # Dict form is taken verbatim -- no auto-split.
        assert step["title"] == "Steak section"
        assert step["summary"] == "Cook the steak"
        assert step["text"] == "Sear 3 min/side"

    def test_rejects_empty(self, mock_client):
        with pytest.raises(ValueError, match="cannot be empty"):
            set_recipe_instructions("soup", "[]")
        mock_client.update_recipe.assert_not_called()


class TestSetRecipeNotes:
    def test_builds_patch_with_titles(self, mock_client):
        set_recipe_notes(
            "soup",
            json.dumps(
                [
                    {"title": "Tip", "text": "Toast spices first."},
                    {"text": "Untitled note."},
                ]
            ),
        )
        _, patch_arg = mock_client.update_recipe.call_args.args
        assert patch_arg == {
            "notes": [
                {"text": "Toast spices first.", "title": "Tip"},
                {"text": "Untitled note."},
            ]
        }

    def test_rejects_missing_text(self, mock_client):
        with pytest.raises(ValueError, match="with at least 'text'"):
            set_recipe_notes("soup", json.dumps([{"title": "T"}]))
        mock_client.update_recipe.assert_not_called()


class TestSetRecipeImageFromUrl:
    def test_returns_image(self, mock_client):
        mock_client.set_recipe_image_from_url.return_value = {"image": "Xy12"}
        result = set_recipe_image_from_url("soup", "https://example.com/a.jpg")
        mock_client.set_recipe_image_from_url.assert_called_once_with(
            "soup", "https://example.com/a.jpg"
        )
        assert result == {"slug": "soup", "image": "Xy12"}

    def test_rejects_bad_url(self, mock_client):
        with pytest.raises(ValueError, match="http"):
            set_recipe_image_from_url("soup", "ftp://example.com/a.jpg")
        mock_client.set_recipe_image_from_url.assert_not_called()


def _tag(name: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "groupId": str(uuid.uuid4()),
        "name": name,
        "slug": name.lower(),
    }


class TestSetRecipeTags:
    def test_reuses_existing_and_creates_missing(self, mock_client):
        quick = _tag("Quick")
        vegan = _tag("vegan")
        # search is fuzzy; only the case-insensitive exact name counts
        mock_client.search_tags.side_effect = lambda name: {
            "quick": [_tag("Quickish"), quick],
            "Vegan": [],
        }[name]
        mock_client.create_tag.return_value = vegan
        set_recipe_tags("soup", json.dumps(["quick", "Vegan"]))
        mock_client.create_tag.assert_called_once_with({"name": "Vegan"})
        slug, patch_arg = mock_client.update_recipe.call_args.args
        assert slug == "soup"
        assert patch_arg == {
            "tags": [
                {"id": quick["id"], "name": "Quick", "slug": "quick"},
                {"id": vegan["id"], "name": "vegan", "slug": "vegan"},
            ]
        }

    def test_dedupes_case_insensitively(self, mock_client):
        mock_client.search_tags.return_value = [_tag("Quick")]
        set_recipe_tags("soup", json.dumps(["Quick", "quick ", "QUICK"]))
        assert mock_client.search_tags.call_count == 1
        _, patch_arg = mock_client.update_recipe.call_args.args
        assert len(patch_arg["tags"]) == 1

    def test_empty_list_clears(self, mock_client):
        set_recipe_tags("soup", "[]")
        _, patch_arg = mock_client.update_recipe.call_args.args
        assert patch_arg == {"tags": []}

    def test_rejects_non_strings(self, mock_client):
        with pytest.raises(ValueError, match="JSON array of strings"):
            set_recipe_tags("soup", "[1]")
        mock_client.update_recipe.assert_not_called()

    def test_rejects_blank_name(self, mock_client):
        with pytest.raises(ValueError, match="empty names"):
            set_recipe_tags("soup", json.dumps(["ok", "  "]))
        mock_client.update_recipe.assert_not_called()


class TestSetRecipeCategories:
    def test_sets_recipe_category(self, mock_client):
        dinner = _tag("Dinner")
        mock_client.search_categories.return_value = [dinner]
        set_recipe_categories("soup", json.dumps(["dinner"]))
        mock_client.create_category.assert_not_called()
        _, patch_arg = mock_client.update_recipe.call_args.args
        assert patch_arg == {
            "recipeCategory": [{"id": dinner["id"], "name": "Dinner", "slug": "dinner"}]
        }

    def test_creates_missing(self, mock_client):
        mock_client.search_categories.return_value = []
        mock_client.create_category.return_value = _tag("Brunch")
        set_recipe_categories("soup", json.dumps(["Brunch"]))
        mock_client.create_category.assert_called_once_with({"name": "Brunch"})


RECIPE_ID = "11111111-1111-4111-8111-111111111111"
EVENT_ID = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def timeline_client(mock_client):
    mock_client.get_recipe.return_value = {"id": RECIPE_ID, "slug": "soup"}
    mock_client.create_timeline_event.return_value = {
        "id": EVENT_ID,
        "recipeId": RECIPE_ID,
        "subject": "Made it",
        "eventType": "info",
        "eventMessage": None,
        "timestamp": "2026-11-19T18:00:00Z",
        "image": "does not have image",
    }
    return mock_client


class TestCreateTimelineEvent:
    def test_posts_info_event_and_bumps_last_made(self, timeline_client):
        timeline_client.get_household_recipe.return_value = {
            "lastMade": "2026-11-01T23:59:59"
        }
        result = create_timeline_event(
            "soup", "Made it", "Great", "2026-11-19T18:00:00+00:00"
        )
        body = timeline_client.create_timeline_event.call_args.args[0]
        assert body == {
            "recipeId": RECIPE_ID,
            "subject": "Made it",
            "eventType": "info",
            "eventMessage": "Great",
            "timestamp": "2026-11-19T18:00:00+00:00",
        }
        timeline_client.update_recipe_last_made.assert_called_once_with(
            "soup", "2026-11-19T18:00:00+00:00"
        )
        assert result["last_made_updated"] is True
        assert result["event"]["id"] == EVENT_ID

    def test_keeps_newer_last_made(self, timeline_client):
        timeline_client.get_household_recipe.return_value = {
            "lastMade": "2026-12-01T00:00:00Z"
        }
        result = create_timeline_event("soup", "Made it", "", "2026-11-19T18:00Z")
        timeline_client.update_recipe_last_made.assert_not_called()
        assert result["last_made_updated"] is False

    def test_sets_last_made_when_never_made(self, timeline_client):
        timeline_client.get_household_recipe.return_value = {"lastMade": None}
        create_timeline_event("soup", "Made it")
        timeline_client.update_recipe_last_made.assert_called_once()

    def test_defaults_timestamp_to_now(self, timeline_client):
        timeline_client.get_household_recipe.return_value = {"lastMade": None}
        create_timeline_event("soup", "Made it")
        body = timeline_client.create_timeline_event.call_args.args[0]
        assert body["eventMessage"] is None
        assert body["timestamp"].endswith("+00:00")

    def test_accepts_recipe_id(self, timeline_client):
        timeline_client.get_household_recipe.return_value = {"lastMade": None}
        create_timeline_event(RECIPE_ID, "Made it")
        timeline_client.get_recipe.assert_called_once_with(RECIPE_ID)
        timeline_client.get_household_recipe.assert_called_once_with("soup")

    def test_rejects_bad_timestamp(self, timeline_client):
        with pytest.raises(ValueError, match="ISO 8601"):
            create_timeline_event("soup", "Made it", "", "last tuesday")
        timeline_client.create_timeline_event.assert_not_called()


class TestListTimelineEvents:
    def test_filters_by_recipe_slug(self, timeline_client):
        timeline_client.list_timeline_events.return_value = {"items": []}
        list_timeline_events(RECIPE_ID, page=2, per_page=5)
        kwargs = timeline_client.list_timeline_events.call_args.kwargs
        assert kwargs == {
            "query_filter": 'recipe.slug="soup"',
            "page": 2,
            "per_page": 5,
        }


class TestUpdateTimelineEvent:
    def test_sends_only_given_fields(self, mock_client):
        mock_client.update_timeline_event.return_value = {"id": EVENT_ID}
        update_timeline_event(EVENT_ID, event_message="Better with lime")
        mock_client.update_timeline_event.assert_called_once_with(
            EVENT_ID, {"eventMessage": "Better with lime"}
        )

    def test_rejects_no_changes(self, mock_client):
        with pytest.raises(ValueError, match="no changes"):
            update_timeline_event(EVENT_ID)


class TestDeleteTimelineEvent:
    def test_rejects_non_uuid(self, mock_client):
        with pytest.raises(ValueError, match="UUID"):
            delete_timeline_event("nope")
        mock_client.delete_timeline_event.assert_not_called()


class TestMain:
    def test_stdio_by_default(self):
        with patch("mealie_mcp.mcp") as fake:
            main([])
        fake.run.assert_called_once_with(transport="stdio")

    def test_http_on_loopback_with_tunnel_host(self):
        with patch("mealie_mcp.mcp") as fake:
            fake.settings.transport_security.allowed_hosts = ["127.0.0.1:*"]
            fake.settings.transport_security.allowed_origins = []
            main(["--http", "--port", "9930", "--allowed-host", "mcp.example.com"])
        assert fake.settings.host == "127.0.0.1"
        assert fake.settings.port == 9930
        security = fake.settings.transport_security
        assert security.allowed_hosts == ["127.0.0.1:*", "mcp.example.com"]
        assert security.allowed_origins == ["https://mcp.example.com"]
        fake.run.assert_called_once_with(transport="streamable-http")
