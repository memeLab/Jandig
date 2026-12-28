from functools import wraps
from unittest.mock import patch

import pytest
from django.template.backends.jinja2 import Template
from django.template.context import make_context
from django.test.signals import template_rendered


@pytest.fixture(scope="session", autouse=True)
def capture_jinja_context():
    # Django's test client instruments Django templates, but not Jinja templates.
    render = Template.render

    @wraps(render)
    def render_with_context(template, context=None, request=None):
        template.name = template.origin.template_name
        template_rendered.send(
            sender=template, template=template, context=make_context(context, request)
        )
        return render(template, context, request)

    with patch.object(Template, "render", render_with_context):
        yield
