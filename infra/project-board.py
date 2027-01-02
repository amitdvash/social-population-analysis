"""Reads and updates the team's GitHub Project board; run by .github/workflows/project-board.yml.

Without ISSUES it lists the board. With ISSUES it adds those issues of this repository to the
board and sets their ITERATION and STATUS. The log is public and the board is not, so only
issue numbers, iterations and statuses are printed, never titles or draft items.
"""

import json
import os
import sys
import urllib.request
from datetime import UTC, date, datetime, timedelta
from typing import Any

PROJECT_QUERY = """
query($owner: String!, $title: String!) {
  user(login: $owner) {
    projectsV2(first: 20, query: $title) {
      nodes {
        id
        title
        fields(first: 50) {
          nodes {
            ... on ProjectV2SingleSelectField { id name options { id name } }
            ... on ProjectV2IterationField {
              id
              name
              configuration { iterations { id title startDate duration } }
            }
          }
        }
      }
    }
  }
}"""

ITEMS_QUERY = """
query($project: ID!, $iterationField: String!, $after: String) {
  node(id: $project) {
    ... on ProjectV2 {
      items(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          content { ... on Issue { number state repository { nameWithOwner } } }
          iteration: fieldValueByName(name: $iterationField) {
            ... on ProjectV2ItemFieldIterationValue { title }
          }
          status: fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
        }
      }
    }
  }
}"""

ISSUE_QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) { issue(number: $number) { id } }
}"""

ADD_MUTATION = """
mutation($project: ID!, $issue: ID!) {
  addProjectV2ItemById(input: {projectId: $project, contentId: $issue}) { item { id } }
}"""

SET_MUTATION = """
mutation($project: ID!, $item: ID!, $field: ID!, $value: ProjectV2FieldValue!) {
  updateProjectV2ItemFieldValue(
    input: {projectId: $project, itemId: $item, fieldId: $field, value: $value}
  ) { projectV2Item { id } }
}"""


def graphql(query: str, **variables: Any) -> dict[str, Any]:
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['PROJECT_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if "errors" in answer:
        sys.exit("GitHub refused: " + "; ".join(error["message"] for error in answer["errors"]))
    data: dict[str, Any] = answer["data"]
    return data


def find_project(owner: str, title: str) -> dict[str, Any]:
    found = graphql(PROJECT_QUERY, owner=owner, title=title)["user"]["projectsV2"]["nodes"]
    for project in found:
        if project["title"] == title:
            return dict(project)
    sys.exit("The board was not found. Check PROJECT_TITLE and the token's project scope.")


def find_field(project: dict[str, Any], key: str, name: str | None = None) -> dict[str, Any]:
    """The first field that has key (only its own type does), and the name if one is given."""
    for field in project["fields"]["nodes"]:
        if key in field and name in (None, field["name"]):
            return dict(field)
    sys.exit(f"The board has no field with {key}.")


def choose_iteration(iterations: list[dict[str, Any]], wanted: str, today: date) -> dict[str, Any]:
    """wanted is "current", "next" or an iteration's title, in any letter case."""
    wanted = wanted.casefold()
    for iteration in sorted(iterations, key=lambda each: str(each["startDate"])):
        start = date.fromisoformat(iteration["startDate"])
        is_current = start <= today < start + timedelta(days=iteration["duration"])
        if (
            wanted == iteration["title"].casefold()
            or (wanted == "current" and is_current)
            or (wanted == "next" and start > today)
        ):
            return iteration
    titles = ", ".join(each["title"] for each in iterations)
    sys.exit(f'No iteration matches "{wanted}". Use current, next or a title: {titles}')


def choose_status(options: list[dict[str, Any]], wanted: str) -> dict[str, Any]:
    for option in options:
        if option["name"].casefold() == wanted.casefold():
            return option
    names = ", ".join(option["name"] for option in options)
    sys.exit(f'No status matches "{wanted}". Statuses: {names}')


def list_board(project: dict[str, Any], repository: str) -> None:
    iteration_field = find_field(project, "configuration")["name"]
    after = None
    while True:
        page = graphql(
            ITEMS_QUERY, project=project["id"], iterationField=iteration_field, after=after
        )["node"]["items"]
        for item in page["nodes"]:
            issue = item["content"]
            # Drafts, pull requests and items the token cannot read have no issue fields.
            if not issue or issue["repository"]["nameWithOwner"] != repository:
                continue
            iteration = (item["iteration"] or {}).get("title", "no iteration")
            status = (item["status"] or {}).get("name", "no status")
            print(f"#{issue['number']} | {issue['state'].lower()} | {iteration} | {status}")
        if not page["pageInfo"]["hasNextPage"]:
            return
        after = page["pageInfo"]["endCursor"]


def update_issues(
    project: dict[str, Any], repository: str, numbers: list[int], iteration: str, status: str
) -> None:
    owner, repo = repository.split("/")
    # Everything is looked up before the first change, so a typo changes nothing.
    values = []
    if iteration:
        field = find_field(project, "configuration")
        chosen = choose_iteration(
            field["configuration"]["iterations"], iteration, datetime.now(UTC).date()
        )
        values.append((field["id"], {"iterationId": chosen["id"]}, chosen["title"]))
    if status:
        field = find_field(project, "options", "Status")
        chosen = choose_status(field["options"], status)
        values.append((field["id"], {"singleSelectOptionId": chosen["id"]}, chosen["name"]))
    issue_ids = {
        number: graphql(ISSUE_QUERY, owner=owner, repo=repo, number=number)["repository"]["issue"][
            "id"
        ]
        for number in numbers
    }
    for number, issue_id in issue_ids.items():
        # Returns the existing item when the issue is already on the board.
        added = graphql(ADD_MUTATION, project=project["id"], issue=issue_id)
        item_id = added["addProjectV2ItemById"]["item"]["id"]
        for field_id, value, _ in values:
            graphql(SET_MUTATION, project=project["id"], item=item_id, field=field_id, value=value)
        print(" | ".join([f"#{number}", "on the board", *(label for _, _, label in values)]))


def main() -> None:
    repository = os.environ["GITHUB_REPOSITORY"]
    try:
        numbers = [int(number) for number in os.environ["ISSUES"].split()]
    except ValueError:
        sys.exit("ISSUES takes numbers separated by spaces, such as: 12 34")
    iteration, status = os.environ["ITERATION"].strip(), os.environ["STATUS"].strip()
    if not numbers and (iteration or status):
        sys.exit("ITERATION and STATUS need ISSUES.")
    project = find_project(repository.split("/")[0], os.environ["PROJECT_TITLE"])
    if numbers:
        update_issues(project, repository, numbers, iteration, status)
    else:
        list_board(project, repository)


if __name__ == "__main__":
    main()
