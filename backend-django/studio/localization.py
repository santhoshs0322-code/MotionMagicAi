"""Translate only public static UI text; never account/project/prompt data or scripts."""
from functools import lru_cache
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path

from django.utils.cache import patch_vary_headers

from .experience import language


@lru_cache(maxsize=1)
def messages():
    return json.loads((Path(__file__).parent/'static/motion_web/locales.json').read_text(encoding='utf-8'))


class LocalizeHTML(HTMLParser):
    def __init__(self, code):
        super().__init__(convert_charrefs=False)
        self.catalog = messages()[code]
        self.output = []
        self.skip = []

    def handle_starttag(self, tag, attrs):
        self.output.append(self.get_starttag_text())
        if tag in ('script', 'style', 'textarea', 'option', 'title'):
            self.skip.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.output.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self.output.append('</'+tag+'>')
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()

    def handle_data(self, text):
        key = text.strip()
        translated = self.catalog.get(key) if not self.skip else None
        if translated:
            self.output.append(text[:len(text)-len(text.lstrip())]+'<span data-i18n="'+escape(key, quote=True)+'">'+escape(translated)+'</span>'+text[len(text.rstrip()):])
        else:
            self.output.append(text)

    def handle_entityref(self, name): self.output.append('&'+name+';')
    def handle_charref(self, name): self.output.append('&#'+name+';')
    def handle_decl(self, decl): self.output.append('<!'+decl+'>')
    def handle_comment(self, text): self.output.append('<!--'+text+'-->')


class WebLocaleMiddleware:
    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path not in ('/', '/app/', '/app/pricing/') or response.status_code != 200:
            return response
        code = language(request)
        if code != 'en':
            parser = LocalizeHTML(code)
            parser.feed(response.content.decode('utf-8'))
            response.content = ''.join(parser.output).replace('lang="en"', 'lang="'+code+'"', 1).encode()
            response['Content-Length'] = len(response.content)
        response['Cache-Control'] = 'private, no-store'
        response['Content-Language'] = code
        patch_vary_headers(response, ('Cookie', 'Accept-Language', 'X-Motion-Country'))
        return response
