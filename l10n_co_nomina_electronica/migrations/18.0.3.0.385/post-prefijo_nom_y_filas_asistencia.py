# -*- coding: utf-8 -*-
"""Prefijo temporal PRE-NOM -> NOM (secuencias y recibos ya numerados) y filas «Asistencia» sin valor que quedaron guardadas (Q-64)."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    renombrados, omitidos = env['hr.payslip']._ne_migrar_prefijo_temporal()
    for slip_id, antes, despues in renombrados:
        _logger.info('NOM: recibo %s: %s -> %s', slip_id, antes, despues)
    for slip_id, numero, motivo in omitidos:
        _logger.warning('NOM: recibo %s conserva %s: %s', slip_id, numero, motivo)
    _logger.info('NOM: %s recibos renombrados, %s sin renombrar', len(renombrados), len(omitidos))
    _logger.info('Q-64: %s filas de asistencia sin valor borradas', env['l10n.co.payslip.concepto']._borrar_filas_de_asistencia())
