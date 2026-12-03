# -*- coding: utf-8 -*-
# Part of InSoTech. See LICENSE file for full copyright and licensing details.
"""Liquidación con datos que no están en el sistema (30-nov-2026, caso de una empresa que empieza a usar la nómina con contratos antiguos): lo que no se puede leer de las nóminas confirmadas se declara en una
novedad y, sin ella, la liquidación no se confirma. Nada se supone en silencio."""

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_amount, format_date

_NOVEDAD_VACACIONES = 'CO_LIQ_VAC_EXT'
_CONFIRMADOS = ('done', 'paid')


class HrPayslipLiquidacionDatos(models.Model):
    _inherit = 'hr.payslip'

    l10n_co_ne_liq_datos_revisados = fields.Boolean(
        string='Datos fuera del sistema revisados', copy=False, tracking=True,
        help='Liquidación con meses sin nómina en el sistema: confirma que revisó los meses sin nómina, el ingreso, el tipo de contrato y su fecha de fin. «Calcular hoja» la quita.')
    l10n_co_ne_liq_revisado_por = fields.Many2one('res.users', string='Datos revisados por', readonly=True, copy=False)
    l10n_co_ne_liq_revisado_el = fields.Datetime(string='Fecha de la revisión', readonly=True, copy=False)

    l10n_co_ne_liq_pagado_fuera_hasta = fields.Date(
        string='Mes del retiro pagado fuera hasta', copy=False, tracking=True,
        help='Último día del mes del retiro que ya se pagó fuera del sistema. La liquidación paga y cotiza desde el día siguiente. Si registra en Odoo la nómina de esos días, manda el recibo.')
    l10n_co_ne_liq_salario_fuera = fields.Monetary(
        string='Salario pagado fuera en esos días', copy=False, tracking=True,
        help='Salario completo (sin auxilio de transporte; en salario integral, el 100 %: el sistema aplica el factor) de esos días: suma a la base del mes para el tramo del fondo de solidaridad y el tope de la exoneración. No se cotiza otra vez sobre él.')

    def _ne_liq_fuera_estado(self):
        """``(fecha, salario, error)`` de lo pagado fuera que VALE: ``(False, 0, False)`` si no hay dato, no es liquidación o una nómina confirmada ya cubre esos días (manda el recibo)."""
        self.ensure_one()
        nada = (False, 0.0, False)
        fecha, salario = self.l10n_co_ne_liq_pagado_fuera_hasta, self.l10n_co_ne_liq_salario_fuera
        if not (fecha or salario) or not (self.contract_id and self.date_to and not self.credit_note and self._ne_es_liquidacion()):
            return nada

        def error(texto):
            return False, 0.0, _('Liquidación de %(empleado)s: %(texto)s', empleado=self.employee_id.name, texto=texto)
        if not fecha:
            return error(_('hay un salario pagado fuera y falta «Mes del retiro pagado fuera hasta».'))
        inicio = max(self.date_to.replace(day=1), self.contract_id.date_start)
        if not inicio <= fecha <= self.date_to:
            return error(_('«Mes del retiro pagado fuera hasta» (%(fecha)s) debe estar entre el %(inicio)s y el retiro (%(retiro)s).', fecha=format_date(self.env, fecha),
                           inicio=format_date(self.env, inicio), retiro=format_date(self.env, self.date_to)))
        pagados = self._ne_liq_pagados()
        if pagados and max(pagados.mapped('date_to')) >= fecha:
            return nada
        if pagados.filtered(lambda r: r.date_from <= fecha):
            return error(_('hay una nómina confirmada que cubre solo parte de los días digitados como pagados fuera. Confirme la nómina de los días que faltan, o quite el dato.'))
        if salario <= 0:
            return error(_('digite «Salario pagado fuera en esos días».'))
        return fecha, salario, False

    def _ne_salario_pagado_fuera(self):
        """Lo pagado fuera como suma a la base del mes: en salario integral, al factor salarial (se digita el salario completo)."""
        total = 0.0
        for recibo in self:
            salario = recibo._ne_liq_fuera_estado()[1]
            if salario and recibo.contract_id.l10n_co_ne_integral_salary:
                salario *= recibo._rule_parameter('l10n_co_factor_integral_salary', recibo._ne_fecha_parametros())
            total += salario
        return total

    def _ne_liq_fuera_huella(self):
        self.ensure_one()
        if not (self.l10n_co_ne_liq_pagado_fuera_hasta or self.l10n_co_ne_liq_salario_fuera):
            return None
        fecha, salario, _error = self._ne_liq_fuera_estado()
        return [str(fecha or ''), round(salario, 2)]

    def write(self, vals):
        if 'l10n_co_ne_liq_datos_revisados' in vals:
            marcada = vals['l10n_co_ne_liq_datos_revisados']
            vals = dict(vals, l10n_co_ne_liq_revisado_por=marcada and self.env.uid or False, l10n_co_ne_liq_revisado_el=marcada and fields.Datetime.now() or False)
        return super().write(vals)

    def compute_sheet(self):
        res = super().compute_sheet()
        self.filtered(lambda r: r.state in ('draft', 'verify') and r.l10n_co_ne_liq_datos_revisados).write({'l10n_co_ne_liq_datos_revisados': False})          # lo revisado eran las cifras anteriores
        return res

    def _ne_texto_liq_revision(self):
        """El bloque «Datos fuera del sistema»: lo que hay que revisar antes de confirmar; False si la nómina del contrato está completa."""
        self.ensure_one()
        if not self._ne_liq_aplica_datos():
            return False
        sin_nomina = self._ne_liq_dias_sin_nomina(self.contract_id.date_start)
        fuera, salario_fuera, _error = self._ne_liq_fuera_estado()
        if not (sin_nomina or fuera):
            return False
        contrato = self.contract_id
        tipo = dict(contrato._fields['l10n_co_ne_contract_type'].selection).get(contrato.l10n_co_ne_contract_type, '')
        pagado = _(' Pagado fuera en el mes del retiro hasta el %(fecha)s, salario %(salario)s.', fecha=format_date(self.env, fuera),
                   salario=format_amount(self.env, salario_fuera, self.currency_id)) if fuera else ''
        return pagado.strip() if not sin_nomina else _('Datos fuera del sistema: sin nómina de %(meses)s; ingreso %(ingreso)s; contrato %(tipo)s, fecha de fin %(fin)s; sueldo vigente %(sueldo)s.', meses=self._ne_texto_meses(sin_nomina),
                 ingreso=format_date(self.env, contrato.date_start), tipo=tipo, fin=format_date(self.env, contrato.date_end) if contrato.date_end else _('sin registrar'),
                 sueldo=format_amount(self.env, contrato.wage, self.currency_id)) + pagado

    def _ne_liq_aplica_datos(self):
        self.ensure_one()
        return bool(self.contract_id and self.date_to and not self.credit_note and self._ne_solo_colombia() and self._ne_es_liquidacion()
                    and self._ne_regimen_cotizante()['causa_prestaciones'])

    def _ne_liq_dias_sin_nomina(self, desde):
        """Los días comerciales ``(año, mes, día)`` de ``desde`` (o el ingreso) al último día del mes anterior al retiro que ninguna nómina confirmada del contrato cubre."""
        self.ensure_one()
        inicio, fin = max(desde, self.contract_id.date_start), self.date_to.replace(day=1) - timedelta(days=1)
        if inicio > fin:
            return set()
        general = self.env.ref('l10n_co_nomina_electronica.hr_payroll_structure_co_nomina')
        recibos = self.sudo().search([
            ('contract_id', '=', self.contract_id.id), ('company_id', '=', self.company_id.id), ('struct_id', '=', general.id), ('state', 'in', _CONFIRMADOS),
            ('credit_note', '=', False), ('l10n_co_ne_is_adjustment', '=', False), ('date_to', '>=', inicio), ('date_from', '<=', fin)])
        dias = self._ne_dias_comerciales_del_tramo(inicio, fin)
        for recibo in recibos.filtered(lambda r: not r._ne_rete_reembolsado(self.browse())):
            dias -= self._ne_dias_comerciales_del_tramo(max(recibo.date_from, inicio), min(recibo.date_to, fin))
        return dias

    def _ne_texto_meses(self, dias):
        """Los meses de un conjunto de días comerciales, en texto; si son muchos, el primero, el último y cuántos."""
        self.ensure_one()
        meses = sorted({(anio, mes) for anio, mes, _dia in dias})
        nombres = [format_date(self.env, self.date_to.replace(year=anio, month=mes, day=1), date_format='MMMM yyyy') for anio, mes in meses]
        if len(nombres) > 6:
            return _('%(primero)s a %(ultimo)s (%(cuantos)s meses)', primero=nombres[0], ultimo=nombres[-1], cuantos=len(nombres))
        return ', '.join(nombres)

    def _ne_liq_novedad(self, codigo):
        """Valor de la novedad ``codigo``, o ``None`` si el recibo no la trae (0 es un dato declarado). Negativa, error."""
        self.ensure_one()
        entradas = self.input_line_ids.filtered(lambda e: e.code == codigo)
        if not entradas:
            return None
        if any(e.amount < 0 for e in entradas):
            raise UserError(_('La novedad «%(novedad)s» de %(empleado)s no puede ser negativa.', novedad=entradas[0].input_type_id.name, empleado=self.employee_id.name))
        return sum(entradas.mapped('amount'))

    def _ne_liq_faltantes(self):
        """Lo que falta declarar para confirmar la liquidación: lista de textos."""
        self.ensure_one()
        faltan = []
        if not self._ne_liq_aplica_datos():
            return faltan
        sin_nomina = self._ne_liq_dias_sin_nomina(self.contract_id.date_start)
        if sin_nomina and self._ne_liq_novedad(_NOVEDAD_VACACIONES) is None:
            faltan.append(_('Vacaciones: no hay nómina de %(meses)s y no se sabe cuántos días se disfrutaron o compensaron fuera del sistema. Agregue la novedad «%(novedad)s» (0 si ninguno).',
                            meses=self._ne_texto_meses(sin_nomina), novedad=self.env.ref('l10n_co_nomina_electronica.input_co_liq_vac_ext').name))
        if self._ne_liq_causa_cesantias() and self._ne_liq_novedad('CO_LIQ_CES_SUELDO') is None:
            # CST art. 253: con cambio de sueldo en los últimos tres meses se promedia. Sin nómina de esos meses no se sabe si cambió; con cambio conocido, faltan los meses sin nómina del periodo promediado.
            retiro = self._ne_fin_de_cesantias()
            desde = max(self.contract_id.date_start, retiro - relativedelta(years=1) + timedelta(days=1))          # el periodo que promedian las cesantías
            recientes = self._ne_liq_dias_sin_nomina(max(desde, retiro - timedelta(days=89)))
            del_periodo = self._ne_liq_dias_sin_nomina(desde)
            cambio = bool(del_periodo) and abs(self._ne_salario_para_cesantias(desde, retiro) - self.contract_id.wage) > 1.0
            if recientes or cambio:
                faltan.append(_('Cesantías: no hay nómina de %(meses)s y no se sabe si el sueldo cambió. Agregue la novedad «%(novedad)s» con el sueldo promedio de esos días (el vigente, %(vigente)s, si no cambió).',
                                meses=self._ne_texto_meses(recientes or del_periodo), novedad=self.env.ref('l10n_co_nomina_electronica.input_co_liq_ces_sueldo').name,
                                vigente=format_amount(self.env, self.contract_id.wage, self.currency_id)))
        # Q-116: con pagos variables cargados en el contrato, los meses sin nómina de cada promedio se declaran; sin ninguno, solo se avisa
        if self._ne_variables_sin_declarar() and self._ne_tiene_variables_cargadas():
            faltan += self._ne_textos_variables_sin_declarar()
        return faltan

    def _ne_textos_liq_datos(self):
        """Avisos del recibo sobre los datos de la liquidación."""
        self.ensure_one()
        textos = self._ne_textos_variables_sin_declarar()
        revision = self._ne_texto_liq_revision()
        if revision:
            textos.append(revision)
        faltan = self._ne_liq_faltantes()
        if faltan:
            textos = [t for t in textos if t not in faltan]
            return textos + [_('Esta liquidación de %(empleado)s no se puede confirmar todavía. %(faltan)s', empleado=self.employee_id.name, faltan=' '.join(faltan))]
        return textos

    def _ne_liq_validar_datos(self):
        """Al confirmar: no se confirma una liquidación a la que le faltan datos."""
        for recibo in self:
            faltan = recibo._ne_liq_faltantes()
            revision = recibo._ne_texto_liq_revision()
            if revision and not recibo.l10n_co_ne_liq_datos_revisados:
                faltan.append(_('%s Revíselos y marque «Datos fuera del sistema revisados».', revision))
            if faltan:
                raise UserError(_('No se puede confirmar la liquidación de %(empleado)s. %(faltan)s', empleado=recibo.employee_id.name, faltan=' '.join(faltan)))
