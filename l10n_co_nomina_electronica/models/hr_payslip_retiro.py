# -*- coding: utf-8 -*-
# Part of InSoTech. See LICENSE file for full copyright and licensing details.
"""Q-123: el retiro lo da la liquidación, no la fecha final del contrato, en la nómina electrónica, la PILA y la UGPP (una sola fuente: ``hr.payslip._ne_fecha_retiro``). Cuando el contrato tiene fecha final cumplida y no
hay liquidación confirmada se avisa, sin bloquear."""

from odoo import _, fields, models
from odoo.tools.misc import format_date


class HrPayslipRetiro(models.Model):
    _inherit = 'hr.payslip'

    def _ne_retiro_del_mes(self, inicio, fin):
        """Fecha de retiro (``date`` o False) que va en la planilla o el reporte del periodo: la de la liquidación del contrato de ``self`` (el recibo más reciente) cuyo «Hasta» cae en él. ``self``: ese recibo; se
        miran las liquidaciones del mismo contrato entre los recibos del periodo."""
        self.ensure_one()
        liquidacion = self.env.ref('l10n_co_nomina_electronica.hr_payroll_structure_co_liquidacion')
        liquidaciones = self.sudo().search([
            ('contract_id', '=', self.contract_id.id), ('company_id', '=', self.company_id.id), ('struct_id', '=', liquidacion.id), ('state', 'in', ('done', 'paid')),
            ('credit_note', '=', False), ('l10n_co_ne_is_adjustment', '=', False), ('date_to', '>=', inicio), ('date_to', '<=', fin)])
        texto = liquidaciones._ne_fecha_retiro()
        return fields.Date.to_date(texto) if texto else False

    def _ne_aviso_sin_liquidacion(self, fin):
        """Texto cuando el contrato del recibo termina o terminó a más tardar en ``fin`` y no tiene liquidación confirmada; False en los demás."""
        self.ensure_one()
        contrato = self.contract_id
        if not (contrato.date_end and contrato.date_end <= fin):
            return False
        liquidacion = self.env.ref('l10n_co_nomina_electronica.hr_payroll_structure_co_liquidacion')
        confirmadas = self.sudo().search([
            ('contract_id', '=', contrato.id), ('struct_id', '=', liquidacion.id), ('state', 'in', ('done', 'paid')), ('credit_note', '=', False), ('l10n_co_ne_is_adjustment', '=', False)])
        if confirmadas.filtered(lambda r: not r._ne_rete_reembolsado(self.browse())):
            return False
        return _('El contrato de %(empleado)s termina o terminó el %(fecha)s y no hay liquidación confirmada: va sin novedad de retiro. Si se retiró, confirme la liquidación y genere otra vez; si se prorrogó, actualice la fecha final.',
                 empleado=self.employee_id.name, fecha=format_date(self.env, contrato.date_end))

    def _ne_textos_contrato_vencido(self):
        """Aviso en el recibo cuyo contrato terminó antes del periodo y no tiene liquidación: calcula en cero."""
        self.ensure_one()
        if not (self.contract_id and self.date_from and self.contract_id.date_end and self.contract_id.date_end < self.date_from and self._ne_solo_colombia()) or self._ne_es_liquidacion():
            return []
        if not self._ne_aviso_sin_liquidacion(self.date_from):
            return []
        return [_('El contrato de %(empleado)s terminó el %(fecha)s, antes del periodo de este recibo, y no hay liquidación confirmada: el recibo calcula en cero. Si se prorrogó, actualice la fecha final del contrato.',
                  empleado=self.employee_id.name, fecha=format_date(self.env, self.contract_id.date_end))]
