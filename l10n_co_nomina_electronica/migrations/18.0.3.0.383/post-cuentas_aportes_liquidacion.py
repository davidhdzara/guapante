# -*- coding: utf-8 -*-
"""CC-06: las reglas nuevas de la liquidación toman las cuentas de su homóloga de nómina (por compañía, solo lo vacío)."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    api.Environment(cr, SUPERUSER_ID, {})['hr.salary.rule']._ne_copiar_cuentas_liquidacion()
