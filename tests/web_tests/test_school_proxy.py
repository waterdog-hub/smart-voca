#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-02 - smart-voca - 학교 서버 앞단 nginx의 주소 바꾸기를 흉내 내어 모든 화면이 하위 경로에서 동작하는지 확인한다
# 파일 위치: tests/web_tests/test_school_proxy.py
# 관련 요구사항: VOCA-SUB-033, 「Dockerfile 구성」 R-04, NFR-SCH-03
#
# 점검 워크플로(docker-check.yml)는 첫 화면의 링크만 본다. 이 테스트는 같은 sub_filter 규칙을
# 파이썬으로 옮겨, 로그인 이후 화면과 JS·CSS 파일까지 "앱 밖을 가리키는 주소"가 남지 않는지 본다.
# 규칙을 바꾸지 않는다: 학교 원본 docker-check.yml의 sub_filter 목록과 같아야 한다.

import re
import unittest
from html.parser import HTMLParser

from web.app import STATIC_DIR
from web_tests.support import AuthTestCase

PREFIX = "/2026/voca-check"

# docker-check.yml 의 sub_filter 목록 (순서대로). 첫 두 줄은 //(다른 사이트) 주소를 그대로 두려는 규칙이다
SUB_FILTERS = (
    ('href="//', 'href="//'),
    ('src="//', 'src="//'),
    ('href="/', 'href="@P@/'),
    ("href='/", "href='@P@/"),
    ('src="/', 'src="@P@/'),
    ("src='/", "src='@P@/"),
    ('action="/', 'action="@P@/'),
    ("action='/", "action='@P@/"),
    ("url(/", "url(@P@/"),
    ('fetch("/', 'fetch("@P@/'),
    ("fetch('/", "fetch('@P@/"),
    ("fetch(`/", "fetch(`@P@/"),
    ('href = "/', 'href = "@P@/'),
    ("href = '/", "href = '@P@/"),
)

# 회원 화면. 로그인한 회원으로 열어 본다
MEMBER_PAGES = (
    "/", "/words", "/wordbooks", "/memorize", "/plans?day=1", "/tests", "/tests/history",
    "/stats", "/ranking", "/settings", "/account",
)
PUBLIC_PAGES = ("/login", "/signup", "/forgot-password", "/signup/sent")


def nginx_rewrite(body: str) -> str:
    """nginx sub_filter 처럼 응답 본문을 한 번 훑으며 바꾼다.

    nginx는 한 위치에서 맞는 규칙 하나만 적용하고 바꾼 결과를 다시 훑지 않는다.
    그래서 str.replace 를 차례로 부르지 않고, 모든 규칙을 한 정규식으로 묶어 한 번에 바꾼다.
    """
    table = {source: target.replace("@P@", PREFIX) for source, target in SUB_FILTERS}
    # 긴 규칙을 먼저 맞춘다 (href="// 가 href="/ 보다 먼저)
    pattern = re.compile("|".join(re.escape(source) for source in sorted(table, key=len, reverse=True)))
    return pattern.sub(lambda match: table[match.group(0)], body)


class AttributeCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src", "action") and value:
                self.urls.append((tag, name, value))


def outside_app(url: str) -> bool:
    """앱 밖(서버의 다른 사람 앱)을 가리키는 주소인가. docker-check.yml 5단계와 같은 기준."""
    if url.startswith(("//", "http:", "https:", "#", "mailto:", "javascript:", "data:")):
        return False
    return url.startswith("/") and not url.startswith(PREFIX + "/")


class SchoolProxyTest(AuthTestCase):
    def setUp(self):
        super().setUp()
        self.headers = self.verified_member()
        self.insert_words({f"word{i}": f"뜻{i}" for i in range(6)})
        # 일차와 시험을 하나씩 만들어 암기·시험 화면이 빈 상태가 아니게 한다
        self.client.post("/api/v1/plans", headers=self.headers)

    def assert_no_outside_urls(self, path, html):
        rewritten = nginx_rewrite(html)
        collector = AttributeCollector()
        collector.feed(rewritten)
        bad = [f"{tag} {name}={url}" for tag, name, url in collector.urls if outside_app(url)]
        self.assertEqual(bad, [], f"{path}: 서버가 바꾸지 못하는 주소")
        # auth.js 는 이 링크로 앱 시작 주소를 안다 (D-VOCA04)
        self.assertIn(f'<link rel="home" href="{PREFIX}/">', rewritten, path)

    def test_member_pages_have_no_outside_urls(self):
        for path in MEMBER_PAGES:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200, path)
                self.assert_no_outside_urls(path, response.text)

    def test_public_pages_have_no_outside_urls(self):
        anonymous = self.make_auth_client(ip="anon")
        for path in PUBLIC_PAGES:
            with self.subTest(path=path):
                response = anonymous.get(path)
                self.assertEqual(response.status_code, 200, path)
                self.assert_no_outside_urls(path, response.text)

    def test_test_page_has_no_outside_urls(self):
        started = self.client.post(
            "/api/v1/tests",
            json={"test_format": "subjective", "test_direction": "en_ko", "count": 3},
            headers=self.headers,
        )
        self.assertEqual(started.status_code, 201, started.text)
        path = f"/tests/{started.json()['id']}"
        self.assert_no_outside_urls(path, self.client.get(path).text)

    def test_scripts_have_no_unrewritten_paths(self):
        # 바꾼 뒤에도 따옴표 바로 뒤에 /가 남아 있으면 서버가 못 바꾼 주소다 (변수로 뺀 주소 등)
        leftover = re.compile(r"""["'`]/(?!/)[A-Za-z]""")
        for script in sorted(STATIC_DIR.glob("*.js")):
            with self.subTest(script=script.name):
                rewritten = nginx_rewrite(script.read_text(encoding="utf-8"))
                lines = [
                    line.strip() for line in rewritten.splitlines()
                    if leftover.search(line) and not line.strip().startswith("//")
                ]
                self.assertEqual(lines, [], script.name)

    def test_stylesheet_urls_are_rewritten(self):
        rewritten = nginx_rewrite((STATIC_DIR / "app.css").read_text(encoding="utf-8"))
        urls = re.findall(r"url\(([^)]*)\)", rewritten)
        self.assertGreaterEqual(len(urls), 8)
        self.assertEqual([url for url in urls if not url.startswith(PREFIX + "/")], [])

    def test_redirects_and_cookies_stay_relative(self):
        # 서버는 Location 과 쿠키 경로의 앞쪽 / 를 하위 경로로 바꾼다 (proxy_redirect, proxy_cookie_path).
        # 앱이 호스트를 넣은 절대 주소를 쓰면 바꾸지 못하므로 / 로 시작하는지만 본다
        anonymous = self.make_auth_client(ip="anon")
        response = anonymous.get("/words", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["location"].startswith("/login?next="))
        login = self.login()
        for cookie in login.headers.get_list("set-cookie"):
            with self.subTest(cookie=cookie.split("=")[0]):
                self.assertIn("Path=/", cookie)


class RewriteRuleTest(unittest.TestCase):
    """흉내 낸 규칙 자체가 nginx 와 같게 동작하는지."""

    def test_rules_apply_once(self):
        self.assertEqual(nginx_rewrite('href="/login"'), f'href="{PREFIX}/login"')
        self.assertEqual(nginx_rewrite('href="//cdn.example"'), 'href="//cdn.example"')
        self.assertEqual(nginx_rewrite('location.href = "/memorize";'), f'location.href = "{PREFIX}/memorize";')
        self.assertEqual(nginx_rewrite("fetch(`/api/v1/tests/${id}`)"), f"fetch(`{PREFIX}/api/v1/tests/${{id}}`)")

    def test_variables_are_not_rewritten(self):
        # 주소를 변수로 빼면 서버가 바꾸지 못한다. 그래서 R-04가 금지한다
        self.assertEqual(nginx_rewrite('const API = "/api/v1/words";'), 'const API = "/api/v1/words";')


if __name__ == "__main__":
    unittest.main()
