# -*- coding: utf-8 -*-
"""CC-06 + Q-08: la liquidación causa los aportes del empleador y el FSP, y las vacaciones compensadas entran en la base de Caja, SENA e ICBF."""

import re
from datetime import date

from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .test_retefuente_mes import TestRetefuenteMes

_COMPARTIDAS = ('CO_DIAS_ARL', 'CO_DIAS_PARAF', 'CO_IBC_ARL', 'CO_IBC_PARAF', 'CO_FSP', 'CO_SALUD_CIA', 'CO_PENSION_CIA', 'CO_ARL_CIA', 'CO_CCF_CIA', 'CO_SENA_CIA', 'CO_ICBF_CIA')


@tagged('post_install', '-at_install')
class TestLiquidacionAportes(TestRetefuenteMes):

    def _liquidada(self, salario=3000000.0, retiro=date(2026, 9, 30), pagar_quincena=True):
        contrato = self._contrato(salario=salario, periodicidad='semi-monthly', date_start=date(2026, 1, 1))
        primera = self._hecho(self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 15))) if pagar_quincena else None
        liquidacion = self._recibo(contrato, contrato.date_start, retiro, estructura=self.liquidacion, l10n_co_ne_liquidacion_cause='renuncia', l10n_co_ne_liq_ces_fuera=True,
                                   novedades=[('CO_LIQ_VAC_EXT', 0.0)])
        return primera, liquidacion

    def _regla(self, estructura, codigo):
        return estructura.rule_ids.filtered(lambda r: r.code == codigo)

    def test_las_formulas_compartidas_son_iguales_en_nomina_y_liquidacion(self):
        for codigo in _COMPARTIDAS:
            with self.subTest(codigo=codigo):
                nomina, liquidacion = self._regla(self.general, codigo), self._regla(self.liquidacion, codigo)
                self.assertEqual(len(liquidacion), 1)
                for campo in ('sequence', 'category_id', 'condition_select', 'condition_python', 'amount_python_compute', 'l10n_co_ne_dian_concept'):
                    self.assertEqual(liquidacion[campo], nomina[campo], campo)

    def test_la_liquidacion_causa_pension_arl_y_caja_sobre_los_dias_pendientes(self):
        _primera, liquidacion = self._liquidada()
        self.assertEqual(self._total(liquidacion, 'CO_DIAS_PARAF'), 15.0)
        self.assertGreater(self._total(liquidacion, 'CO_PENSION_CIA'), 0.0)
        self.assertGreater(self._total(liquidacion, 'CO_ARL_CIA'), 0.0)
        self.assertAlmostEqual(self._total(liquidacion, 'CO_CCF_CIA'), self._total(liquidacion, 'CO_IBC_PARAF') * 0.04, delta=1.0)

    def test_las_compensadas_entran_en_la_base_de_caja_y_el_consolidado_da_lo_mismo(self):
        primera, liquidacion = self._liquidada()
        compensadas = self._total(liquidacion, 'CO_LIQ_VACACIONES')
        self.assertGreater(compensadas, 0.0)
        self.assertAlmostEqual(self._total(liquidacion, 'CO_IBC_PARAF'), self._total(liquidacion, 'CO_IBC_SALARIAL') + compensadas, delta=1.0)
        self._hecho(liquidacion)
        consolidado = self.env['l10n.co.ibc.mensual']._refrescar(self.company, liquidacion.employee_id, date(2026, 9, 1))
        for campo, codigo in (('ibc_paraf', 'CO_IBC_PARAF'), ('dias_paraf', 'CO_DIAS_PARAF'), ('dias_arl', 'CO_DIAS_ARL')):
            self.assertAlmostEqual(consolidado[campo], self._total(primera, codigo) + self._total(liquidacion, codigo), delta=1.0, msg=campo)

    def test_el_fsp_se_decide_con_la_base_del_mes_y_entra_en_el_neto(self):
        _primera, liquidacion = self._liquidada(salario=8000000.0)          # media base no llega a 4 SMMLV; el mes sí
        fsp = self._total(liquidacion, 'CO_FSP')
        self.assertAlmostEqual(fsp, -80000.0, delta=100.0)          # 1 % de los 8.000.000 del mes (la quincena no descontó)
        def raiz(categoria):          # las prestaciones son hijas de DEV: el neto se compara con los árboles DEV y DEDU, no con las categorías por su nombre
            while categoria.parent_id:
                categoria = categoria.parent_id
            return categoria.code
        self.assertEqual(raiz(liquidacion.line_ids.filtered(lambda l: l.code == 'CO_FSP').category_id), 'DEDU')
        suma = sum(l.total for l in liquidacion.line_ids if raiz(l.category_id) in ('DEV', 'DEDU'))
        self.assertAlmostEqual(self._total(liquidacion, 'CO_LIQ_NETO'), suma, delta=2.0)

    def test_con_diez_salarios_minimos_en_el_mes_completa_salud_sena_e_icbf_de_la_quincena(self):
        primera, liquidacion = self._liquidada(salario=20000000.0)
        base = self._total(primera, 'CO_IBC_PARAF') + self._total(liquidacion, 'CO_IBC_PARAF')
        self.assertAlmostEqual(self._total(primera, 'CO_ICBF_CIA') + self._total(liquidacion, 'CO_ICBF_CIA'), base * 0.03, delta=2.0)

    def test_las_cuentas_se_copian_por_compania_y_no_pisan_las_puestas(self):
        otra = self.env['res.company'].create({'name': 'Compañía Cuentas Dos', 'country_id': self.env.ref('base.co').id})
        companias = self.company | otra
        puesta = {}
        for compania in companias:
            cuenta = {n: self.env['account.account'].with_company(compania).create({'name': 'Cuenta %s %s' % (n, compania.id), 'code': '51%s%s' % (n, compania.id), 'account_type': 'expense',
                                                                                   'company_ids': [(6, 0, compania.ids)]}) for n in (1, 2)}
            for codigo in ('CO_CCF_CIA', 'CO_ARL_CIA'):
                self._regla(self.general, codigo).with_company(compania).account_debit = cuenta[1]
                self._regla(self.liquidacion, codigo).with_company(compania).account_debit = False
            self._regla(self.liquidacion, 'CO_ARL_CIA').with_company(compania).account_debit = cuenta[2]
            puesta[compania] = cuenta
        self.env['hr.salary.rule']._ne_copiar_cuentas_liquidacion(companias)
        for compania, cuenta in puesta.items():
            self.assertEqual(self._regla(self.liquidacion, 'CO_CCF_CIA').with_company(compania).account_debit, cuenta[1])
            self.assertEqual(self._regla(self.liquidacion, 'CO_ARL_CIA').with_company(compania).account_debit, cuenta[2])

    def test_una_regla_con_valor_sin_cuenta_cuya_homologa_la_tiene_no_deja_confirmar(self):
        _primera, liquidacion = self._liquidada()
        cuenta = self.env['account.account'].create({'name': 'Gasto Caja', 'code': '510999', 'account_type': 'expense'})
        self._regla(self.general, 'CO_CCF_CIA').with_company(self.company).account_debit = cuenta
        self._regla(self.liquidacion, 'CO_CCF_CIA').with_company(self.company).write({'account_debit': False, 'account_credit': False})
        with self.assertRaisesRegex(UserError, 'les falta una cuenta'):
            liquidacion._ne_validar_cuentas_de_aportes_liquidacion()

    def test_en_salario_integral_las_compensadas_entran_al_factor_y_no_al_cien(self):
        contrato = self._contrato(salario=25000000.0, periodicidad='monthly', date_start=date(2026, 1, 1), l10n_co_ne_integral_salary=True)
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 9, 30), estructura=self.liquidacion, l10n_co_ne_liquidacion_cause='renuncia', l10n_co_ne_liq_ces_fuera=True,
                                   novedades=[('CO_LIQ_VAC_EXT', 0.0)])
        compensadas = self._total(liquidacion, 'CO_LIQ_VACACIONES')
        self.assertGreater(compensadas, 0.0)
        self.assertAlmostEqual(self._total(liquidacion, 'CO_IBC_PARAF'), self._total(liquidacion, 'CO_IBC_SALARIAL') + compensadas * 0.7, delta=2.0)

    # ── mes del retiro pagado fuera del sistema ──
    def _con_pago_fuera(self, salario=3000000.0, hasta=date(2026, 9, 15), pagado=None, **extra):
        contrato = self._contrato(salario=salario, periodicidad='semi-monthly', date_start=date(2026, 1, 1))
        liquidacion = self._recibo(contrato, contrato.date_start, date(2026, 9, 20), estructura=self.liquidacion, l10n_co_ne_liquidacion_cause='renuncia', l10n_co_ne_liq_ces_fuera=True,
                                   novedades=[('CO_LIQ_VAC_EXT', 0.0)], l10n_co_ne_liq_pagado_fuera_hasta=hasta, l10n_co_ne_liq_salario_fuera=salario / 2 if pagado is None else pagado, **extra)
        return contrato, liquidacion

    def test_pagado_fuera_hasta_el_15_con_retiro_el_20_paga_y_cotiza_cinco_dias(self):
        _contrato, liquidacion = self._con_pago_fuera()
        self.assertEqual(self._total(liquidacion, 'CO_DIAS_SP'), 5.0)
        self.assertAlmostEqual(self._total(liquidacion, 'CO_LIQ_SALARIOS'), 500000.0, delta=1.0)
        self.assertIn('Pagado fuera', liquidacion._ne_texto_liq_revision())

    def test_la_fecha_fuera_del_mes_del_retiro_da_error(self):
        for fecha in (date(2026, 8, 31), date(2026, 9, 21)):
            with self.subTest(fecha=fecha):
                _contrato, liquidacion = self._con_pago_fuera(hasta=fecha, calculado=False)
                with self.assertRaisesRegex(UserError, 'debe estar entre'):
                    liquidacion._ne_liq_pagado_hasta()

    def test_si_despues_se_registra_la_quincena_manda_el_recibo_y_pide_recalcular(self):
        contrato, liquidacion = self._con_pago_fuera()
        huella = liquidacion._ne_huella_calculo()
        self._hecho(self._recibo(contrato, date(2026, 9, 1), date(2026, 9, 15)))
        self.assertNotEqual(liquidacion._ne_huella_calculo(), huella)
        self.assertEqual(liquidacion._ne_salario_pagado_fuera(), 0.0)
        liquidacion.compute_sheet()
        self.assertEqual(self._total(liquidacion, 'CO_DIAS_SP'), 5.0)

    def test_lo_pagado_fuera_decide_el_tramo_del_fondo_de_solidaridad(self):
        _contrato, liquidacion = self._con_pago_fuera(salario=8000000.0, pagado=6000000.0)          # 6.000.000 fuera + 5 días pasan de 4 SMMLV; los 5 días solos, no
        self.assertAlmostEqual(self._total(liquidacion, 'CO_FSP'), -self._total(liquidacion, 'CO_IBC_SP') * 0.01, delta=100.0)

    def test_la_planilla_se_detiene_sin_la_confirmacion_de_mes_incompleto(self):
        _contrato, liquidacion = self._con_pago_fuera()
        asistente = self.env['l10n.co.hr.pila.wizard.v2'].new({'year': '2026', 'month': '9', 'company_id': self.company.id})
        textos = asistente._ne_pila_mes_incompleto(liquidacion)
        self.assertEqual(len(textos), 1)
        self.assertIn(liquidacion.employee_id.name, textos[0])

    def test_con_una_sola_de_las_dos_cuentas_tampoco_confirma_y_nombra_la_que_falta(self):
        _primera, liquidacion = self._liquidada()
        debito, credito = (self.env['account.account'].create({'name': 'Caja %s' % n, 'code': '51099%s' % n, 'account_type': 'expense'}) for n in (7, 8))
        self._regla(self.general, 'CO_CCF_CIA').with_company(self.company).write({'account_debit': debito.id, 'account_credit': credito.id})
        regla = self._regla(self.liquidacion, 'CO_CCF_CIA').with_company(self.company)
        regla.write({'account_debit': debito.id, 'account_credit': False})
        nombre = regla._fields['account_credit']._description_string(self.env)
        with self.assertRaisesRegex(UserError, re.escape(nombre)):
            liquidacion._ne_validar_cuentas_de_aportes_liquidacion()

    def test_en_salario_integral_lo_pagado_fuera_suma_al_factor(self):
        _contrato, liquidacion = self._con_pago_fuera(salario=25000000.0, pagado=10000000.0)
        liquidacion.contract_id.l10n_co_ne_integral_salary = True
        self.assertAlmostEqual(liquidacion._ne_salario_pagado_fuera(), 7000000.0, delta=1.0)

    def test_el_auxilio_y_el_apoyo_de_la_liquidacion_toman_la_cuenta_de_la_nomina(self):
        cuenta = self.env['account.account'].create({'name': 'Auxilio y apoyo', 'code': '510527', 'account_type': 'expense'})
        for codigo in ('CO_AUX_TRANS', 'CO_APOYO_SOST'):
            self._regla(self.general, codigo).with_company(self.company).account_debit = cuenta
            self._regla(self.liquidacion, codigo).with_company(self.company).write({'account_debit': False, 'account_credit': False})
        _primera, liquidacion = self._liquidada(salario=1750905.0)
        self.assertGreater(self._total(liquidacion, 'CO_AUX_TRANS'), 0.0, 'Premisa: hay auxilio en los días pendientes')
        with self.assertRaisesRegex(UserError, 'les falta una cuenta'):
            liquidacion._ne_validar_cuentas_de_aportes_liquidacion()
        self.env['hr.salary.rule']._ne_copiar_cuentas_liquidacion(self.company)
        for codigo in ('CO_AUX_TRANS', 'CO_APOYO_SOST'):
            self.assertEqual(self._regla(self.liquidacion, codigo).with_company(self.company).account_debit, cuenta, codigo)
