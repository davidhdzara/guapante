# -*- coding: utf-8 -*-
"""Q-123: el retiro que va a la PILA y a la UGPP es el de la liquidación; la fecha final del contrato solo da avisos."""

from datetime import date

from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes


@tagged('post_install', '-at_install')
class TestRetiroPilaUgpp(TestRetefuenteMes):

    _SEPTIEMBRE = (date(2026, 9, 1), date(2026, 9, 30))

    def _nomina(self, contrato):
        return self._hecho(self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 15)))

    def _mensual(self, **extra):
        return self._contrato(salario=3000000.0, periodicidad='semi-monthly', **extra)

    def test_retiro_liquidado_sin_fecha_final_marca_retiro(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        liquidacion = self._hecho(self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion))
        self.assertFalse(contrato.date_end)
        self.assertEqual(liquidacion._ne_retiro_del_mes(*self._SEPTIEMBRE), date(2026, 9, 20))
        self.assertEqual(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE), date(2026, 9, 20))
        self.assertFalse(nomina._ne_aviso_sin_liquidacion(date(2026, 9, 30)))

    def test_un_fijo_con_fecha_cumplida_sin_liquidacion_no_marca_y_avisa(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        contrato.date_end = date(2026, 9, 20)
        self.assertFalse(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE))
        self.assertIn(contrato.employee_id.name, nomina._ne_aviso_sin_liquidacion(date(2026, 9, 30)))
        posterior = self._recibo(contrato, date(2026, 10, 1), date(2026, 10, 15), calculado=False)
        self.assertIn('calcula en cero', ' '.join(posterior._ne_textos_contrato_vencido()))

    def test_una_liquidacion_cancelada_no_marca_retiro(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        liquidacion = self._hecho(self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion))
        liquidacion.action_payslip_cancel()
        self.assertFalse(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE))

    def test_una_liquidacion_reembolsada_no_marca_retiro(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        liquidacion = self._hecho(self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion))
        liquidacion.refund_sheet()
        reembolso = self._reembolso_de(liquidacion)
        self.assertEqual(len(reembolso), 1)
        self._hecho(reembolso)
        self.assertFalse(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE))
        self.assertFalse(liquidacion._ne_retiro_del_mes(*self._SEPTIEMBRE))

    def test_la_liquidacion_confirmada_despues_marca_el_retiro_al_generar_otra_vez(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion)
        self.assertFalse(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE))
        self._hecho(liquidacion)
        self.assertEqual(nomina._ne_retiro_del_mes(*self._SEPTIEMBRE), date(2026, 9, 20))

    def test_el_asistente_pila_avisa_el_contrato_vencido_sin_liquidacion(self):
        contrato = self._mensual(date_start=date(2026, 1, 1))
        nomina = self._nomina(contrato)
        contrato.date_end = date(2026, 9, 20)
        asistente = self.env['l10n.co.hr.pila.wizard.v2'].new({'year': '2026', 'month': '9', 'company_id': self.company.id})
        self.assertIn(contrato.employee_id.name, asistente._ne_pila_avisos_de_retiro(nomina))

    def test_la_liquidacion_de_un_aprendiz_se_puede_confirmar_y_marca_retiro(self):
        contrato = self._contrato(salario=1750905.0, periodicidad='monthly', date_start=date(2026, 1, 1), l10n_co_pila_tipo_cotizante='19', l10n_co_ne_contract_type='4')
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion)
        self.assertTrue(self._confirmar(liquidacion).called)
        self._hecho(liquidacion)
        self.assertEqual(liquidacion._ne_retiro_del_mes(*self._SEPTIEMBRE), date(2026, 9, 20))
