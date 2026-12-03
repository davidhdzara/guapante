# -*- coding: utf-8 -*-
"""Q-116: vacaciones disfrutadas e indemnización con salario variable (CST arts. 64 y 192)."""

from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes


@tagged('post_install', '-at_install')
class TestVacacionesVariable(TestRetefuenteMes):

    def _mensual(self, ingreso=date(2026, 8, 1)):
        return self._contrato(salario=3000000.0, periodicidad='monthly', date_start=ingreso)

    def _mes(self, contrato, mes, **variables):
        contrato.generate_work_entries(date(2026, mes, 1), date(2026, mes, 30))
        return self._hecho(self._recibo(contrato, date(2026, mes, 1), date(2026, mes, 30 if mes in (9, 11) else 31), novedades=list(variables.items())))

    def _vacaciones(self, contrato):
        contrato.generate_work_entries(date(2026, 10, 1), date(2026, 10, 31))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 10, 5), date(2026, 10, 9))
        return self._recibo(contrato, date(2026, 10, 1), date(2026, 10, 31))

    def test_con_comisiones_el_dia_de_vacaciones_sube_y_las_extras_no_cuentan(self):
        contrato = self._mensual()
        for mes in (8, 9):
            self._mes(contrato, mes, CO_COMISIONES=600000.0, CO_HED=10.0)
        recibo = self._vacaciones(contrato)
        self.assertAlmostEqual(recibo._ne_valor_dia_vacaciones(), (3000000.0 + 600000.0) / 30.0, delta=1.0)
        linea = recibo.line_ids.filtered(lambda l: l.code == 'CO_VAC')
        self.assertAlmostEqual(linea.total, linea.quantity * 120000.0, delta=5.0)

    def test_sin_variables_es_el_sueldo_de_siempre(self):
        contrato = self._mensual()
        for mes in (8, 9):
            self._mes(contrato, mes)
        recibo = self._vacaciones(contrato)
        self.assertEqual(recibo._ne_valor_dia_vacaciones(), 100000.0)
        self.assertIsNone(recibo._ne_vac_variable_huella())

    def test_con_variables_cargadas_y_meses_sin_nomina_la_liquidacion_no_se_confirma(self):
        contrato = self._mensual(ingreso=date(2026, 1, 1))
        self._mes(contrato, 9, CO_COMISIONES=600000.0)
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 10, 31), estructura=self.liquidacion, novedades=[('CO_LIQ_VAC_EXT', 0.0), ('CO_LIQ_CES_SUELDO', 3000000.0)],
                                   l10n_co_ne_liquidacion_cause='sin_justa_causa')
        self.assertTrue(liquidacion._ne_variables_sin_declarar())
        with self.assertRaisesRegex(UserError, 'Pagos variables'):
            liquidacion._ne_liq_validar_datos()

    def test_sin_variables_cargadas_solo_avisa(self):
        contrato = self._mensual(ingreso=date(2026, 1, 1))
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 10, 31), estructura=self.liquidacion, novedades=[('CO_LIQ_VAC_EXT', 0.0), ('CO_LIQ_CES_SUELDO', 3000000.0)],
                                   l10n_co_ne_liquidacion_cause='sin_justa_causa')
        self.assertTrue(liquidacion._ne_textos_variables_sin_declarar())
        self.assertNotIn('Pagos variables', ' '.join(liquidacion._ne_liq_faltantes()))

    def test_dos_ausencias_con_promedio_distinto_cada_nodo_lleva_su_valor(self):
        contrato = self._mensual()
        contrato.generate_work_entries(date(2026, 10, 1), date(2026, 10, 31))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 10, 5), date(2026, 10, 9))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 10, 19), date(2026, 10, 23))
        # Se fija el promedio de cada ausencia (0 y 600.000): lo que se prueba es el reparto a la regla y a cada nodo
        self.patch(self.env.registry['hr.payslip'], '_ne_variable_antes_de', lambda recibo, inicio: {
            'promedio': 0.0 if inicio.day < 10 else 600000.0, 'inicio': contrato.date_start, 'corte': inicio, 'recibos': [], 'faltan': [], 'novedad': None})
        recibo = self._recibo(contrato, date(2026, 10, 1), date(2026, 10, 31))
        _total, detalle = recibo._ne_ausencia_habil_tramo('CO_VAC')
        dias = {str(ini): d for _a, d, ini, _f in detalle}          # la búsqueda de ausencias no las trae en orden de fecha: cada nodo se identifica por su inicio
        devengados = {}
        recibo._dev_prestaciones({'VacacionesComunes': recibo.line_ids.filtered(lambda l: l.code == 'CO_VAC')}, devengados)
        nodos = devengados['Vacaciones']['VacacionesComunes']
        self.assertEqual(len(nodos), 2)
        pagos = {nodo['FechaInicio']: float(nodo['Pago']) for nodo in nodos}
        self.assertEqual(set(pagos), {'2026-10-05', '2026-10-19'})
        self.assertAlmostEqual(pagos['2026-10-05'], dias['2026-10-05'] * 100000.0, delta=2.0)
        self.assertAlmostEqual(pagos['2026-10-19'], dias['2026-10-19'] * 120000.0, delta=2.0)

    def test_si_falta_el_valor_de_una_ausencia_se_reparte_por_dias(self):
        contrato = self._mensual()
        contrato.generate_work_entries(date(2026, 10, 1), date(2026, 10, 31))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 10, 5), date(2026, 10, 9))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 10, 19), date(2026, 10, 23))
        recibo = self._recibo(contrato, date(2026, 10, 1), date(2026, 10, 31))
        total, detalle = recibo._ne_ausencia_habil_tramo('CO_VAC')
        self.patch(self.env.registry['hr.payslip'], '_ne_vacaciones_por_ausencia', lambda r: [(detalle[0][0], 5.0, detalle[0][2], detalle[0][3], 100000.0, None)])
        self.assertEqual(recibo._ne_pagos_por_ausencia(1000000.0, detalle, total), [1000000.0 * (d / total) for _a, d, _i, _f in detalle])

    def test_el_recargo_nocturno_si_cuenta_en_vacaciones(self):
        contrato = self._mensual()
        for mes in (8, 9):
            self._mes(contrato, mes, CO_HRN=20.0)
        recibo = self._vacaciones(contrato)
        self.assertGreater(recibo._ne_valor_dia_vacaciones(), 100000.0)
        self.assertEqual(recibo._ne_vacaciones_por_ausencia()[0][5]['inicio'], contrato.date_start, 'Con menos de un año se promedia el tiempo servido')

    def _liquidar(self, contrato, retiro=date(2026, 9, 30), novedades=()):
        return self._recibo(contrato, contrato.date_start, retiro, estructura=self.liquidacion, novedades=novedades, l10n_co_ne_liquidacion_cause='sin_justa_causa', l10n_co_ne_liq_ces_fuera=True)

    def _linea(self, recibo):
        return recibo.line_ids.filtered(lambda l: l.code == 'CO_LIQ_INDEMNIZACION')

    def test_las_extras_si_cuentan_en_la_indemnizacion(self):
        contrato = self._mensual()
        for mes in (8, 9):
            self._mes(contrato, mes, CO_HED=10.0)
        self.assertGreater(self._liquidar(contrato)._ne_salario_indemnizacion(), 3000000.0)

    def test_un_mes_sin_nomina_avisa_y_la_novedad_entra_en_el_promedio(self):
        contrato = self._mensual()
        self._mes(contrato, 9, CO_COMISIONES=600000.0)
        recibo = self._vacaciones(contrato)
        self.assertTrue(recibo._ne_textos_vacaciones_sin_nomina())
        valor_sin = recibo._ne_valor_dia_vacaciones()
        recibo.write({'input_line_ids': [Command.create({'input_type_id': self.env.ref('l10n_co_nomina_electronica.input_co_liq_vac_var').id, 'amount': 0.0})]})
        recibo.compute_sheet()
        self.assertFalse(recibo._ne_textos_vacaciones_sin_nomina())
        self.assertLess(recibo._ne_valor_dia_vacaciones(), valor_sin, 'Con 0 declarado, agosto cuenta como mes sin variables')

    def test_con_variables_cargadas_y_la_novedad_en_cero_la_liquidacion_se_confirma(self):
        contrato = self._mensual(ingreso=date(2026, 1, 1))
        contrato.employee_id.l10n_co_fondo_cesantias_id = self.env['res.partner'].create({'name': 'Fondo Variable', 'l10n_co_entity_type': 'cesantias'})
        self._mes(contrato, 9, CO_COMISIONES=600000.0)
        liquidacion = self._liquidar(contrato, novedades=[('CO_LIQ_VAC_EXT', 0.0), ('CO_LIQ_CES_SUELDO', 3000000.0), ('CO_VAR_PRIMA_CES', 0.0), ('CO_LIQ_VAR_PRIMA', 0.0)])
        self.assertFalse(liquidacion._ne_variables_sin_declarar())
        liquidacion.l10n_co_ne_liq_datos_revisados = True
        self.assertTrue(self._confirmar(liquidacion).called, 'El nativo se llama solo si pasaron las comprobaciones')

    def test_el_salario_integral_sin_variables_es_el_sueldo(self):
        contrato = self._contrato(salario=25000000.0, periodicidad='monthly', date_start=date(2026, 1, 1), l10n_co_ne_integral_salary=True)
        self.assertEqual(self._liquidar(contrato)._ne_salario_indemnizacion(), 25000000.0)

    def test_lo_variable_puede_cambiar_el_tramo_de_diez_salarios_minimos(self):
        sin, con = (self._liquidar(self._contrato(salario=15000000.0, periodicidad='monthly', date_start=date(2026, 1, 1)), novedades=novedades)
                    for novedades in ((), [('CO_VAR_PRIMA_CES', 45000000.0)]))
        self.assertGreater(con._ne_salario_indemnizacion(), 17509050.0)
        self.assertEqual((self._linea(sin).quantity, self._linea(con).quantity), (30.0, 20.0))

    def test_en_fijo_y_obra_el_valor_del_dia_lleva_el_promedio(self):
        for tipo, dias, esperados in (('1', 30.0, 30.0), ('3', 5.0, 15.0)):
            with self.subTest(tipo=tipo):
                contrato = self._contrato(salario=3000000.0, periodicidad='monthly', date_start=date(2026, 8, 1), l10n_co_ne_contract_type=tipo, date_end=date(2026, 10, 30))
                for mes in (8, 9):
                    self._mes(contrato, mes, CO_COMISIONES=600000.0)
                linea = self._linea(self._liquidar(contrato, novedades=[('CO_LIQ_INDEMNIZ', dias)]))
                self.assertEqual(linea.quantity, esperados)
                self.assertAlmostEqual(linea.amount, 120000.0, delta=1.0)

    def test_un_recibo_reembolsado_no_entra_en_el_promedio(self):
        contrato = self._mensual()
        agosto, septiembre = (self._mes(contrato, mes, CO_COMISIONES=600000.0) for mes in (8, 9))
        septiembre.refund_sheet()
        reembolso = self._reembolso_de(septiembre)
        self.assertEqual(len(reembolso), 1)
        self._hecho(reembolso)          # un reembolso sin confirmar no anula nada
        variable = self._vacaciones(contrato)._ne_vacaciones_por_ausencia()[0][5]
        self.assertEqual([r for r, _v in variable['recibos']], [agosto])
