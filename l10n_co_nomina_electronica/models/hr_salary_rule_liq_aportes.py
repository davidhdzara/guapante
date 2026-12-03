# -*- coding: utf-8 -*-
# Part of InSoTech. See LICENSE file for full copyright and licensing details.
"""CC-06: las reglas de aportes de la liquidación y sus cuentas. La actualización copia las de su homóloga de nómina (por compañía y solo lo vacío); al confirmar, una regla con valor y sin cuenta cuya homóloga sí
tiene, detiene: sin cuenta no habría apunte y el faltante no se vería."""

import logging

from odoo import _, api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

_CODIGOS = ('CO_FSP', 'CO_SALUD_CIA', 'CO_PENSION_CIA', 'CO_ARL_CIA', 'CO_CCF_CIA', 'CO_SENA_CIA', 'CO_ICBF_CIA',
            'CO_AUX_TRANS', 'CO_APOYO_SOST')          # devengados de la liquidación que entran en el neto: sin cuenta el asiento no cuadra
_CUENTAS = ('account_debit', 'account_credit')


class HrSalaryRule(models.Model):
    _inherit = 'hr.salary.rule'

    def _ne_homologa_de_nomina(self):
        self.ensure_one()
        nomina = self.env.ref('l10n_co_nomina_electronica.hr_payroll_structure_co_nomina')
        return self.with_context(active_test=False).search([('struct_id', '=', nomina.id), ('code', '=', self.code)], limit=1)

    @api.model
    def _ne_copiar_cuentas_liquidacion(self, companias=None):
        liquidacion = self.env.ref('l10n_co_nomina_electronica.hr_payroll_structure_co_liquidacion')
        reglas = self.sudo().with_context(active_test=False).search([('struct_id', '=', liquidacion.id), ('code', 'in', _CODIGOS)])
        for compania in companias or self.env['res.company'].sudo().search([]):
            for regla in reglas.with_company(compania):
                origen = regla._ne_homologa_de_nomina().with_company(compania)
                valores = {campo: origen[campo].id for campo in _CUENTAS if origen and origen[campo] and not regla[campo]}
                if valores:
                    regla.write(valores)
                    _logger.info('CC-06: cuentas copiadas de la nómina a %s de la liquidación en %s: %s', regla.code, compania.name,
                                 ', '.join('%s=%s' % (campo, origen[campo].display_name) for campo in valores))


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    def _ne_validar_cuentas_de_aportes_liquidacion(self):
        for recibo in self.filtered(lambda r: r.state in ('draft', 'verify') and r._ne_es_liquidacion()):
            faltan = []
            for linea in recibo.line_ids.filtered(lambda l: l.code in _CODIGOS and l.total):
                regla = linea.salary_rule_id.sudo().with_company(recibo.company_id)
                origen = regla._ne_homologa_de_nomina().with_company(recibo.company_id)
                sin = [regla._fields[campo]._description_string(self.env) for campo in _CUENTAS if origen and origen[campo] and not regla[campo]]          # cada cuenta que la homóloga tiene
                if sin:
                    faltan.append('%s (%s)' % (regla.name, ', '.join(sin)))
            if faltan:
                raise UserError(_('No se puede confirmar la liquidación de %(empleado)s: en %(compania)s estas reglas tienen valor y les falta una cuenta contable: %(reglas)s. Asígneles las cuentas de la regla del mismo nombre de la nómina.',
                                  empleado=recibo.employee_id.name, compania=recibo.company_id.name, reglas=', '.join(faltan)))
