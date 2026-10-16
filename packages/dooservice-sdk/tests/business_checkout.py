"""A production checkout for the reading's tests: one module of the customer's and one from a submodule."""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode

PROJECT = "acme"


class Checkout:
    @staticmethod
    def make(projects_dir: Path) -> Environment:
        addons = projects_dir / PROJECT / "production" / "addons"
        (addons / "acme_sales" / "models").mkdir(parents=True)
        (addons / "acme_sales" / "__manifest__.py").write_text("{'name': 'Acme sales', 'depends': ['sale']}")
        (addons / "acme_sales" / "models" / "order.py").write_text(
            "from odoo import fields, models\n\n"
            "class SaleOrder(models.Model):\n    _inherit = 'sale.order'\n    channel = fields.Char()\n\n"
            "    def action_confirm(self):\n        return super().action_confirm()\n"
        )
        (addons / "oca" / "sale_order_type").mkdir(parents=True)
        (addons / "oca" / "sale_order_type" / "__manifest__.py").write_text("{'name': 'Types'}")
        (addons / ".gitmodules").write_text('[submodule "oca"]\n\tpath = oca\n\turl = https://github.com/OCA/sale\n')
        return Environment(
            id=uuid.uuid4(),
            name="production",
            project_id=uuid.uuid4(),
            mode=EnvironmentMode.PRODUCTION,
            commit="4f1c2a9",
            odoo_version="19.0",
            config=EnvironmentConfig(pg_db_name="acme"),
        )
