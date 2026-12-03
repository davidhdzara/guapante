# -*- coding: utf-8 -*-
# Part of InSoTech. See LICENSE file for full copyright and licensing details.
"""Q-116: vacaciones disfrutadas e indemnización con salario variable.

Vacaciones (CST art. 192): cada ausencia se paga con el sueldo más el promedio de lo variable de los 12 meses anteriores a su inicio (o del tiempo servido), con las reglas marcadas «se promedia» que además son
«Base de vacaciones» (quedan fuera las horas extras y los recargos de descanso). Indemnización (CST art. 64; CSJ SL1659-2025): sueldo más el promedio de todo lo que «se promedia» en los 12 meses al retiro, sin auxilio de
transporte; ese salario decide también el tramo de 10 SMMLV. Sin pagos variables, los valores son los de siempre."""

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, models
from odoo.tools.misc import format_date

_NOVEDAD_VACACIONES = 'CO_LIQ_VAC_VAR'
_NOVEDAD_PRESTACIONES = 'CO_VAR_PRIMA_CES'


class HrPayslipVacacionesVariable(models.Model):
    _inherit = 'hr.payslip'

    def _ne_promedia_variable_fijo(self):
        """¿El recibo puede promediar lo variable? No: sin contrato, fuera de Colombia o de un aprendiz (su apoyo no promedia)."""
        self.ensure_one()
        return bool(self.contract_id and self.date_from and self.date_to and self._ne_solo_colombia() and not self._ne_es_aprendiz_validado())

    def _ne_variable_antes_de(self, inicio_ausencia):
        """El promedio variable que suma al sueldo de unas vacaciones que empiezan en ``inicio_ausencia`` (ver ``_ne_promedio_variable``); None si no hay ventana."""
        self.ensure_one()
        desde = max(self.contract_id.date_start, inicio_ausencia - relativedelta(years=1))
        hasta = inicio_ausencia - timedelta(days=1)
        if desde > hasta or not self._ne_promedia_variable_fijo():
            return None
        return self._ne_promedio_variable(desde, hasta, 'l10n_co_ne_base_vacaciones', _NOVEDAD_VACACIONES, incluir_mes_final=inicio_ausencia.day == 1)

    def _ne_vacaciones_por_ausencia(self):
        """``[(ausencia o None, días, desde, hasta, valor del día, promedio)]`` de las vacaciones disfrutadas que paga el recibo. Sin ausencia registrada (novedad manual), una sola fila con el inicio del periodo."""
        self.ensure_one()
        dias_mes = self._rule_parameter('l10n_co_dias_mes_comercial', self.date_to if self._ne_es_liquidacion() else self.date_from)
        _total, detalle = self._ne_ausencia_habil_tramo('CO_VAC')
        tramos = [(ausencia, dias, ini, fin) for ausencia, dias, ini, fin in detalle] or [(None, 1.0, self._ne_tramo_pagable_periodo()[0], self.date_to)]
        filas = []
        for ausencia, dias, ini, fin in tramos:
            variable = self._ne_variable_antes_de(ausencia.request_date_from if ausencia else ini)
            promedio = variable['promedio'] if variable else 0.0
            filas.append((ausencia, dias, ini, fin, (self.contract_id.wage + promedio) / dias_mes, variable))
        return filas

    def _ne_valor_dia_vacaciones(self):
        """Para ``CO_VAC`` y ``CO_LIQ_VAC_DISFRUTADAS``: el valor del día, ponderado por los días de cada ausencia."""
        self.ensure_one()
        filas = self._ne_vacaciones_por_ausencia()
        dias = sum(f[1] for f in filas)
        if len({round(f[4], 6) for f in filas}) == 1 or not dias:
            return filas[0][4]
        return sum(f[1] * f[4] for f in filas) / dias

    def _ne_pagos_por_ausencia(self, total, detalle, dias_totales):
        """El ``Pago`` de cada nodo ``VacacionesComunes`` del XML: ``total`` (la línea del recibo) en proporción a días por valor del día de cada ausencia."""
        self.ensure_one()
        valores = {f[0].id: f[4] for f in self._ne_vacaciones_por_ausencia() if f[0]}
        completos = all(ausencia.id in valores for ausencia, *_r in detalle)          # si falta alguna no se pondera: se reparte por días
        pesos = [dias * valores[ausencia.id] for ausencia, dias, _ini, _fin in detalle] if completos else []
        suma = sum(pesos)
        if not suma or len({round(valores[a.id], 6) for a, *_r in detalle}) == 1:
            return [total * (dias / dias_totales) if dias_totales > 0 else 0.0 for _a, dias, _i, _f in detalle]
        return [total * peso / suma for peso in pesos]

    # ── indemnización ──
    def _ne_variable_indemnizacion(self):
        """El promedio de todo lo variable de los 12 meses al retiro (o del tiempo servido); None si no aplica."""
        self.ensure_one()
        if not (self._ne_es_liquidacion() and self._ne_promedia_variable_fijo()):
            return None
        desde = max(self.contract_id.date_start, self.date_to - relativedelta(years=1) + timedelta(days=1))
        return self._ne_promedio_variable(desde, self.date_to, 'l10n_co_ne_promedia_variable', _NOVEDAD_PRESTACIONES)

    def _ne_salario_indemnizacion(self):
        """Para ``CO_LIQ_INDEMNIZACION``: sueldo del contrato más el promedio de lo variable."""
        self.ensure_one()
        variable = self._ne_variable_indemnizacion()
        return self.contract_id.wage + (variable['promedio'] if variable else 0.0)

    # ── huella, avisos y datos que faltan ──
    def _ne_vac_variable_huella(self):
        """Lo que estos promedios leen de otros recibos; None si no hay nada variable (no cambia la huella)."""
        self.ensure_one()
        if not (self.contract_id and self.date_from and self.date_to and self._ne_solo_colombia()):
            return None
        codigos = set(self.struct_id.rule_ids.mapped('code'))
        partes = []
        if codigos & {'CO_VAC', 'CO_LIQ_VAC_DISFRUTADAS'} and self.env['hr.leave'].sudo().search_count([
                ('employee_id', '=', self.employee_id.id), ('state', '=', 'validate'), ('holiday_status_id.work_entry_type_id.code', '=', 'CO_VAC'),
                ('request_date_from', '<=', self.date_to), ('request_date_to', '>=', self.date_from)]):
            partes += [round(f[5]['promedio'], 2) for f in self._ne_vacaciones_por_ausencia() if f[5] and f[5]['promedio']]
        if 'CO_LIQ_INDEMNIZACION' in codigos and self.l10n_co_ne_liquidacion_cause == 'sin_justa_causa':
            variable = self._ne_variable_indemnizacion()
            if variable and variable['promedio']:
                partes.append(['indemnizacion', round(variable['promedio'], 2)])
        return partes or None

    def _ne_tiene_variables_cargadas(self):
        """¿El contrato tiene en el sistema algún pago variable confirmado (reglas «se promedia»)?"""
        self.ensure_one()
        return bool(self.env['hr.payslip.line'].sudo().search_count([
            ('slip_id.contract_id', '=', self.contract_id.id), ('slip_id.state', 'in', ('done', 'paid')), ('slip_id', 'not in', self.ids),
            ('salary_rule_id.l10n_co_ne_promedia_variable', '=', True), ('total', '!=', 0)]))

    def _ne_variables_sin_declarar(self):
        """En la liquidación, ``[(de qué, meses, novedad)]``: los promedios de indemnización y vacaciones con meses sin nómina y sin la novedad de lo no registrado (prima y cesantías ya lo avisan)."""
        self.ensure_one()
        if not (self._ne_es_liquidacion() and self._ne_promedia_variable_fijo() and self._ne_regimen_cotizante()['causa_prestaciones']):
            return []
        revisar = []
        if self.l10n_co_ne_liquidacion_cause == 'sin_justa_causa':
            revisar.append((_('la indemnización'), self._ne_variable_indemnizacion(), 'input_co_var_prima_ces'))
        for ausencia, _dias, _ini, _fin, _valor, variable in (self._ne_vacaciones_por_ausencia() if self._ne_ausencia_habil_tramo('CO_VAC')[0] else []):
            revisar.append((_('las vacaciones disfrutadas'), variable, 'input_co_liq_vac_var'))
        return [(de_que, variable['faltan'], self.env.ref('l10n_co_nomina_electronica.%s' % novedad).name)
                for de_que, variable, novedad in revisar if variable and variable['faltan'] and variable['novedad'] is None]

    def _ne_textos_vacaciones_sin_nomina(self):
        """Aviso (no bloquea) del recibo de nómina que paga vacaciones cuyo promedio tiene meses sin nómina y no trae la novedad. En la liquidación lo dice ``_ne_textos_variables_sin_declarar``."""
        self.ensure_one()
        if self._ne_es_liquidacion() or not (self._ne_promedia_variable_fijo() and self.line_ids.filtered(lambda l: l.code == 'CO_VAC' and l.total)):
            return []
        meses = sorted({m for *_r, variable in self._ne_vacaciones_por_ausencia() if variable and variable['novedad'] is None for m in variable['faltan']})
        if not meses:
            return []
        return [_('Vacaciones de %(empleado)s: no hay nómina de %(meses)s para promediar lo variable. Si hubo pagos variables en esos meses, digítelos en «%(novedad)s».', empleado=self.employee_id.name,
                  meses=', '.join(format_date(self.env, m, date_format='MMMM yyyy') for m in meses), novedad=self.env.ref('l10n_co_nomina_electronica.input_co_liq_vac_var').name)]

    def _ne_textos_variables_sin_declarar(self):
        self.ensure_one()
        faltan = self._ne_variables_sin_declarar()
        return [_('Pagos variables de %(empleado)s: para %(de_que)s no hay nómina de %(meses)s. Digite en «%(novedad)s» lo pagado en esos meses (0 si no hubo).', empleado=self.employee_id.name, de_que=de_que,
                  meses=', '.join(format_date(self.env, m, date_format='MMMM yyyy') for m in meses), novedad=novedad) for de_que, meses, novedad in faltan]
