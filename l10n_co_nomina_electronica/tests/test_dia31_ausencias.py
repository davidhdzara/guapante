# -*- coding: utf-8 -*-
""".384: en un mes de 31 días las ausencias que se siguen no suman un día de más y el sueldo nunca es negativo."""

from datetime import date

from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes


@tagged('post_install', '-at_install')
class TestDia31Ausencias(TestRetefuenteMes):

    def _octubre(self, *ausencias, desde=date(2026, 10, 1)):
        contrato = self._contrato(salario=6000000.0, periodicidad='monthly', date_start=date(2026, 1, 1))
        for xmlid, ini, fin in ausencias:
            self._ausencia(contrato, xmlid, ini, fin)
        return self._recibo(contrato, desde, date(2026, 10, 31), calculado=False)

    def _dias(self, recibo, codigo='CO_INC_COMUN'):
        return recibo._ne_ausencia_calendario(codigo)

    def test_la_prorroga_que_empieza_el_31_no_suma_y_el_tramo_llega_hasta_ese_dia(self):
        recibo = self._octubre(('hr_leave_type_co_inc_comun', date(2026, 10, 1), date(2026, 10, 30)), ('hr_leave_type_co_inc_comun', date(2026, 10, 31), date(2026, 11, 29)))
        total, detalle = self._dias(recibo)
        self.assertEqual((total, recibo._ne_dias_pagables()), (30, 0))
        self.assertEqual([(ini, fin) for _l, _d, ini, fin in detalle], [(date(2026, 10, 1), date(2026, 10, 31))])

    def test_partido_15_y_16_a_31_da_treinta(self):
        recibo = self._octubre(('hr_leave_type_co_inc_comun', date(2026, 10, 1), date(2026, 10, 15)), ('hr_leave_type_co_inc_comun', date(2026, 10, 16), date(2026, 10, 31)))
        total, detalle = self._dias(recibo)
        self.assertEqual((total, len(detalle)), (30, 2))

    def test_la_segunda_quincena_de_un_mes_de_31_da_quince(self):
        recibo = self._octubre(('hr_leave_type_co_inc_comun', date(2026, 10, 16), date(2026, 10, 30)), ('hr_leave_type_co_inc_comun', date(2026, 10, 31), date(2026, 11, 14)),
                               desde=date(2026, 10, 16))
        self.assertEqual((self._dias(recibo)[0], recibo._ne_dias_pagables()), (15, 0))

    def test_incapacidad_y_maternidad_que_se_siguen_no_pasan_de_treinta(self):
        recibo = self._octubre(('hr_leave_type_co_inc_comun', date(2026, 10, 1), date(2026, 10, 30)), ('hr_leave_type_co_lic_mat', date(2026, 10, 31), date(2026, 11, 29)))
        self.assertEqual(self._dias(recibo)[0] + self._dias(recibo, 'CO_LIC_MAT')[0], 30)

    def test_incapacidad_del_1_al_30_y_vacacion_el_31_deja_el_sueldo_en_cero(self):
        # agosto de 2026: el 31 es lunes
        contrato = self._contrato(salario=6000000.0, periodicidad='monthly', date_start=date(2026, 1, 1))
        self._ausencia(contrato, 'hr_leave_type_co_inc_comun', date(2026, 8, 1), date(2026, 8, 30))
        self._ausencia(contrato, 'hr_leave_type_co_vac', date(2026, 8, 31), date(2026, 8, 31))
        recibo = self._recibo(contrato, date(2026, 8, 1), date(2026, 8, 31))
        self.assertEqual(recibo._ne_dias_pagables(), 0)
        self.assertGreaterEqual(self._total(recibo, 'CO_BASICO'), 0.0)
        self.assertEqual(self._total(recibo, 'CO_VAC'), 200000.0, 'El día hábil de vacaciones se paga')
