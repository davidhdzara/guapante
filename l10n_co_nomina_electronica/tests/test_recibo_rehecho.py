# -*- coding: utf-8 -*-
"""Q-28: original + reembolso confirmado + rehecho cuentan solo el rehecho."""

from datetime import date

from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes


@tagged('post_install', '-at_install')
class TestReciboRehecho(TestRetefuenteMes):

    def _original(self):
        contrato = self._contrato(salario=3000000.0, periodicidad='monthly', date_start=date(2026, 1, 1))
        original = self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 30))
        self._hecho(original)
        return contrato, original

    def _rehacer(self, contrato, original):
        original.refund_sheet()
        self._hecho(self._reembolso_de(original))
        rehecho = self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 30))
        self._confirmar(rehecho)
        self._hecho(rehecho)
        return rehecho

    def test_el_rehecho_se_confirma_y_es_el_unico_que_cuenta(self):
        contrato, original = self._original()
        rehecho = self._rehacer(contrato, original)
        self.assertEqual((original | rehecho)._ne_sin_anulados(), rehecho)

    def test_sin_reembolso_o_con_el_reembolso_en_borrador_sigue_bloqueando(self):
        contrato, original = self._original()
        otro = self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 30))
        with self.assertRaises(UserError):
            otro._ne_validar_sin_solape()
        original.refund_sheet()
        with self.assertRaises(UserError):
            otro._ne_validar_sin_solape()

    def test_prima_cesantias_y_promedio_toman_solo_el_rehecho(self):
        contrato, original = self._original()
        rehecho = self._rehacer(contrato, original)
        octubre = self._recibo(contrato, date(2026, 10, 1), date(2026, 10, 31), calculado=False)
        self.assertEqual([t[3] for t in octubre._ne_prima_sueldos_confirmados(date(2026, 9, 1), date(2026, 9, 30))], [rehecho])
        variable = octubre._ne_promedio_variable(date(2026, 9, 1), date(2026, 9, 30), 'l10n_co_ne_base_prima_cesantias', None)
        self.assertNotIn(original.id, [(x[0] if isinstance(x, tuple) else x).id for x in variable['recibos']])

    def test_el_original_anulado_no_se_agrupa_en_el_pago_del_rehecho(self):
        contrato, original = self._original()
        rehecho = self._rehacer(contrato, original)
        self.company.l10n_co_ne_fuente_fecha_pago = 'recibo'          # sin esto la fecha de pago sale de la contabilidad y no hay grupo
        (original | rehecho).sudo().write({'paid_date': date(2026, 9, 30)})
        self.assertNotIn(original, rehecho._ne_grupo_de_pago())
        self.assertIn(rehecho, rehecho._ne_grupo_de_pago())

    def test_un_original_ya_pagado_y_reembolsado_tambien_deja_rehacer_y_no_se_suma(self):
        contrato, original = self._original()
        original.write({'state': 'paid'})
        rehecho = self._rehacer(contrato, original)
        self.assertEqual((original | rehecho)._ne_sin_anulados(), rehecho)
