#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from urllib import request, error

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
DEFAULT_MODEL = os.environ.get("GROK_SEARCH_MODEL", "grok-4.1-fast")

SEARCH_PROMPT = (
    "You are a web search assistant. Return results strictly as a JSON array. "
    "Each item must be an object with keys: title, url, description (20-50 words). "
    "Return only JSON, no extra text."
)

FETCH_PROMPT = (
    "You are a web content fetcher. Given a URL, return the full page content as "
    "structured Markdown. Preserve headings, lists, tables, code blocks, and links."
)

CN_TIME_KEYWORDS = [
    "当前",
    "现在",
    "今天",
    "明天",
    "昨天",
    "本周",
    "上周",
    "下周",
    "这周",
    "本月",
    "上月",
    "下月",
    "这个月",
    "今年",
    "去年",
    "明年",
    "最新",
    "最近",
    "近期",
    "刚刚",
    "刚才",
    "实时",
    "即时",
    "目前",
]

EN_TIME_KEYWORDS = [
    "current",
    "now",
    "today",
    "tomorrow",
    "yesterday",
    "this week",
    "last week",
    "next week",
    "this month",
    "last month",
    "next month",
    "this year",
    "last year",
    "next year",
    "latest",
    "recent",
    "recently",
    "just now",
    "real-time",
    "realtime",
    "up-to-date",
]


def read_json_if_exists(file_path):
    if not file_path or not os.path.exists(file_path):
        return None
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def get_skill_config():
    openclaw_path = os.path.join(os.path.expanduser("~"), ".openclaw", "openclaw.json")
    clawdbot_path = os.path.join(os.path.expanduser("~"), ".clawdbot", "clawdbot.json")

    openclaw_cfg = read_json_if_exists(openclaw_path) or {}
    clawdbot_cfg = read_json_if_exists(clawdbot_path) or {}

    openclaw_skill = (
        openclaw_cfg.get("skills", {})
        .get("entries", {})
        .get("grok-search", {})
    )
    clawdbot_skill = (
        clawdbot_cfg.get("skills", {})
        .get("entries", {})
        .get("grok-search", {})
    )

    def pick(*values):
        for value in values:
            if value:
                return value
        return None

    api_key = pick(
        openclaw_skill.get("apiKey"),
        openclaw_skill.get("config", {}).get("apiKey"),
        clawdbot_skill.get("apiKey"),
        clawdbot_skill.get("config", {}).get("apiKey"),
    )

    base_url = pick(
        openclaw_skill.get("baseUrl"),
        openclaw_skill.get("config", {}).get("baseUrl"),
        openclaw_skill.get("config", {}).get("apiUrl"),
        clawdbot_skill.get("baseUrl"),
        clawdbot_skill.get("config", {}).get("baseUrl"),
        clawdbot_skill.get("config", {}).get("apiUrl"),
    )

    model = pick(
        openclaw_skill.get("config", {}).get("model"),
        clawdbot_skill.get("config", {}).get("model"),
    )

    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
    }


def get_api_key():
    return (
        os.environ.get("GROK_API_KEY")
        or os.environ.get("GROK_SEARCH_API_KEY")
        or os.environ.get("GROKSEARCH_API_KEY")
        or get_skill_config().get("api_key")
    )


def get_base_url():
    return (
        os.environ.get("GROK_API_URL")
        or os.environ.get("GROK_BASE_URL")
        or os.environ.get("GROK_SEARCH_BASE_URL")
        or get_skill_config().get("base_url")
    )


def get_default_model():
    return get_skill_config().get("model") or DEFAULT_MODEL


def build_chat_endpoint(base_url):
    url = base_url.rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    if url.endswith("/v1"):
        return url + "/chat/completions"
    return url + "/v1/chat/completions"


def build_models_endpoint(base_url):
    url = base_url.rstrip("/")
    if url.endswith("/v1"):
        return url + "/models"
    if url.endswith("/chat/completions"):
        return url.rsplit("/chat/completions", 1)[0] + "/models"
    return url + "/v1/models"


def needs_time_context(query):
    for keyword in CN_TIME_KEYWORDS:
        if keyword in query:
            return True
    lower = query.lower()
    for keyword in EN_TIME_KEYWORDS:
        if keyword in lower:
            return True
    return False


def get_local_time_context():
    try:
        local_now = datetime.now().astimezone()
    except Exception:
        local_now = datetime.now(timezone.utc)
    weekday_cn = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    weekday = weekday_cn[local_now.weekday()]
    return (
        "[Current Time Context]\n"
        f"- Date: {local_now.strftime('%Y-%m-%d')} ({weekday})\n"
        f"- Time: {local_now.strftime('%H:%M:%S')}\n"
        f"- Timezone: {local_now.tzname() or 'Local'}\n"
    )


def mask_key(value):
    if not value:
        return ""
    if len(value) <= 8:
        return value[0:2] + "***"
    return value[:3] + "***" + value[-3:]


def load_json_response(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def extract_json_array(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"\[[\s\S]*\]", text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def format_results(results):
    if not results:
        return "No results."
    lines = []
    for idx, item in enumerate(results, 1):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        desc = (item.get("description") or "").strip()
        lines.append(f"{idx}. {title}")
        if url:
            lines.append(f"   {url}")
        if desc:
            lines.append(f"   {desc}")
    return "\n".join(lines)


def send_request(url, api_key, payload, timeout=60, max_attempts=3):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    for attempt in range(1, max_attempts + 1):
        req = request.Request(url, data=data, headers=headers, method="POST")
        try:
            with request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status, resp.headers, body
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in RETRYABLE_STATUS_CODES and attempt < max_attempts:
                retry_after = exc.headers.get("Retry-After")
                delay = 0
                if retry_after and retry_after.isdigit():
                    delay = int(retry_after)
                else:
                    delay = min(2 ** attempt, 10)
                time.sleep(delay)
                continue
            return exc.code, exc.headers, body
        except error.URLError:
            if attempt < max_attempts:
                time.sleep(min(2 ** attempt, 10))
                continue
            raise


def send_get(url, api_key, timeout=30):
    headers = {"Authorization": f"Bearer {api_key}"}
    req = request.Request(url, headers=headers, method="GET")
    with request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, body


def handle_search(args):
    api_key = get_api_key()
    base_url = get_base_url()
    if not api_key or not base_url:
        print("Missing API config. Provide GROK_API_KEY and GROK_API_URL (or config file).", file=sys.stderr)
        sys.exit(1)

    model = args.model or get_default_model()
    platform_prompt = ""
    return_prompt = ""

    if args.platform:
        platform_prompt = "\n\nFocus on these platforms: " + args.platform
    return_prompt = f"\n\nReturn between {args.min_results} and {args.max_results} results."

    time_context = get_local_time_context() + "\n" if needs_time_context(args.query) else ""

    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": SEARCH_PROMPT},
            {
                "role": "user",
                "content": time_context + args.query + platform_prompt + return_prompt,
            },
        ],
    }

    endpoint = build_chat_endpoint(base_url)
    status, _headers, body = send_request(endpoint, api_key, payload)
    if status != 200:
        print(f"API error ({status}): {body[:500]}", file=sys.stderr)
        sys.exit(1)

    response = load_json_response(body) or {}
    content = (
        response.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
        .strip()
    )

    if args.raw:
        print(content)
        return

    results = extract_json_array(content)
    if args.json:
        if results is None:
            print(content)
        else:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    if results is None:
        print(content)
        return

    print(format_results(results))


def handle_fetch(args):
    api_key = get_api_key()
    base_url = get_base_url()
    if not api_key or not base_url:
        print("Missing API config. Provide GROK_API_KEY and GROK_API_URL (or config file).", file=sys.stderr)
        sys.exit(1)

    model = args.model or get_default_model()
    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": FETCH_PROMPT},
            {"role": "user", "content": args.url},
        ],
    }

    endpoint = build_chat_endpoint(base_url)
    status, _headers, body = send_request(endpoint, api_key, payload)
    if status != 200:
        print(f"API error ({status}): {body[:500]}", file=sys.stderr)
        sys.exit(1)

    response = load_json_response(body) or {}
    content = (
        response.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
        .strip()
    )
    print(content)


def handle_config(args):
    api_key = get_api_key()
    base_url = get_base_url()
    status = "ok" if api_key and base_url else "missing"
    payload = {
        "api_url": base_url or "",
        "api_key": mask_key(api_key),
        "config_status": status,
    }

    if args.test and api_key and base_url:
        models_url = build_models_endpoint(base_url)
        try:
            code, body = send_get(models_url, api_key)
            result = load_json_response(body) or {}
            count = len(result.get("data", [])) if isinstance(result, dict) else None
            payload["connection_test"] = {
                "status": "ok" if code == 200 else "error",
                "message": f"HTTP {code}",
                "model_count": count,
            }
        except Exception as exc:
            payload["connection_test"] = {
                "status": "error",
                "message": str(exc),
            }

    print(json.dumps(payload, ensure_ascii=False, indent=2))


def build_parser():
    parser = argparse.ArgumentParser(description="Grok Search (OpenClaw native)")
    sub = parser.add_subparsers(dest="command")

    search_parser = sub.add_parser("search", help="Search the web")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument("--platform", default="", help="Comma-separated platforms")
    search_parser.add_argument("--min-results", type=int, default=3)
    search_parser.add_argument("--max-results", type=int, default=10)
    search_parser.add_argument("--model", default=None)
    search_parser.add_argument("--json", action="store_true", help="Output JSON array")
    search_parser.add_argument("--raw", action="store_true", help="Output raw model content")
    search_parser.set_defaults(func=handle_search)

    fetch_parser = sub.add_parser("fetch", help="Fetch a URL and return Markdown")
    fetch_parser.add_argument("url", help="Target URL")
    fetch_parser.add_argument("--model", default=None)
    fetch_parser.set_defaults(func=handle_fetch)

    config_parser = sub.add_parser("config", help="Show config info")
    config_parser.add_argument("--test", action="store_true", help="Test /models endpoint")
    config_parser.set_defaults(func=handle_config)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if not getattr(args, "command", None):
        parser.print_help()
        sys.exit(1)
    args.func(args)


if __name__ == "__main__":
    main()
