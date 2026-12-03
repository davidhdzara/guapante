# -*- coding: utf-8 -*-
"""Prefijo NOM, filas de asistencia guardadas y % con base en los aportes de la empresa."""

from datetime import date

from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes


@tagged('post_install', '-at_install')
class TestLote385(TestRetefuenteMes):

    def _pagado(self):
        contrato = self._contrato(salario=3000000.0, periodicidad='monthly', date_start=date(2026, 1, 1))
        recibo = self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 30))
        self._hecho(recibo)
        return recibo

    def test_el_recibo_temporal_pasa_a_nom_y_el_que_choca_no(self):
        uno, otro = self._pagado(), self._pagado()
        uno.write({'number': 'PRE-NOM0000009001', 'l10n_co_ne_consecutive': 'PRE-NOM0000009001'})
        otro.write({'number': 'PRE-NOM0000009002', 'l10n_co_ne_consecutive': 'NE9002'})
        tercero = self._pagado()
        tercero.write({'number': 'NOM0000009002'})
        self.env['hr.payslip']._ne_migrar_prefijo_temporal()
        self.assertEqual((uno.number, uno.l10n_co_ne_consecutive), ('NOM0000009001', 'NOM0000009001'))
        self.assertEqual((otro.number, otro.l10n_co_ne_consecutive), ('PRE-NOM0000009002', 'NE9002'))

    def test_la_fila_vieja_de_asistencia_se_borra_sin_tocar_el_recibo(self):
        recibo = self._pagado()
        tipos = recibo._ne_tipos_dias_de_asistencia()
        Concepto = self.env['l10n.co.payslip.concepto'].sudo()
        vieja = Concepto.with_context(ne_regenerar_conceptos=True).create({'slip_id': recibo.id, 'name': tipos[:1].name, 'origen': 'dias', 'quantity': 30.0, 'unidad': 'dias'})
        antes = recibo._ne_huella_de_lineas()
        self.assertGreaterEqual(Concepto._borrar_filas_de_asistencia(), 1)
        self.assertFalse(vieja.exists())
        self.assertEqual((recibo._ne_huella_de_lineas(), recibo.state), (antes, 'done'))

    def test_los_aportes_de_la_empresa_muestran_porcentaje_y_base(self):
        recibo = self._pagado()
        Calculo = self.env['l10n.co.payslip.calculo']
        linea = recibo.line_ids.filtered(lambda l: l.code == 'CO_PENSION_CIA')
        datos = Calculo._base_y_porcentaje_patronal(recibo, linea)
        self.assertEqual(datos['amount'], self._total(recibo, 'CO_IBC_SP'))
        self.assertAlmostEqual(datos['amount'] * datos['rate'] / 100, linea.total, delta=1.0)
        arl = Calculo._base_y_porcentaje_patronal(recibo, recibo.line_ids.filtered(lambda l: l.code == 'CO_ARL_CIA'))
        self.assertEqual(arl['rate'], recibo._ne_pct_arl())
