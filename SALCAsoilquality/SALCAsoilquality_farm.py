# -*- coding: utf-8 -*-
"""
File name: SALCAsoilquality_farm.py
Created on Mon Oct 14 11:28:22 2019

Author: Agroscope, 'Life Cycle Assessment' Research Group, Switzerland
Date: 2026-06-02
Version: 1.0.0
Licence: GNU LGPLv3

Description: 
    This script assesses the impact of agricultural management practices on
    soil quality.

Calculation level:
    Farm (entity comprising all fields, crops and animal groups)

Related scripts: SALCAerosion_field.py, SALCAheavymetal_crop.py,
                 SALCAmapping_ppp.py, SALCAanimal_farm.py, SALCAsoilquality_crop.py
    It uses input from these scripts.
"""

# %% import modules ===========================================================

import datetime as dt
import json as js
import logging
import warnings as w
from importlib import reload
from sys import stderr

import pandas as pd
import numpy as np

from salcaconnector import create_salca_context

# starting sequence
reload(logging)
logging.basicConfig(format = '%(message)s',
                    level = logging.DEBUG)  # logging.DEBUG or logging.INFO

start = dt.datetime.now(tz=None)
logging.info('Start SALCAsoilquality farm')
logging.info('Starting time: %s', start)
logging.info('')

# create salca context
ctx = create_salca_context('farm')
inp, out = ctx.bind()

logging.info('Module run for:')
logging.info('inventory ID %s', ctx.farm.inventory_id)
logging.info('field ID %s', ctx.field_id)
logging.info('crop ID %s', ctx.crop_id)
logging.info('livestock ID %s', ctx.livestock_id)

def warning_format(message, category, *args):
    """define formatting of warning messages"""
    return f'WARNING: {message}\n'
w.formatwarning = warning_format

# %% define functions =========================================================

def read_table(path):
    tab = pd.read_csv(path,
                      sep=';',
                      header=6,
                      encoding='utf-8')
    return tab


def to_number(number):
    """convert a number to int or float depending on the type of number"""
    number = str(number)
    try:
        x = int(number)
    except ValueError:
        x = float(number)
    return x


def result_evaluation(summary_dict):
    ev_result = {}

    # rooting depth
    ev_result['rooting depth'] = summary_dict['rooting depth']

    # large pores
    if summary_dict['large pores'] > 2:
        ev_result['large pores'] = 2
    elif summary_dict['large pores'] > 1:
        ev_result['large pores'] = 1
    elif summary_dict['large pores'] > -1:
        ev_result['large pores'] = 0
    elif summary_dict['large pores'] > -3:
        ev_result['large pores'] = -1
    else:
        ev_result['large pores'] = -2

    # soil texture stability
    if summary_dict['soil texture stability'] > 3:
        ev_result['soil texture stability'] = 2
    elif summary_dict['soil texture stability'] > 1:
        ev_result['soil texture stability'] = 1
    elif summary_dict['soil texture stability'] > -1.5:
        ev_result['soil texture stability'] = 0
    elif summary_dict['soil texture stability'] > -5:
        ev_result['soil texture stability'] = -1
    else:
        ev_result['soil texture stability'] = -2

    # Corg content: only for arable, not for grass
    if 'Corg content' in summary_dict.keys():
        ev_result['Corg content'] = summary_dict['Corg content']

    # organic pollutants
    ev_result['organic pollutants'] = summary_dict['organic pollutants']

    # heavy metal content
    ev_result['heavy metal content'] = summary_dict['heavy metal content']

    # earthworm biomass
    if summary_dict['earth worm biomass'] > 3:
        ev_result['earth worm biomass'] = 2
    elif summary_dict['earth worm biomass'] > 1:
        ev_result['earth worm biomass'] = 1
    elif summary_dict['earth worm biomass'] > -1:
        ev_result['earth worm biomass'] = 0
    elif summary_dict['earth worm biomass'] > -3:
        ev_result['earth worm biomass'] = -1
    else:
        ev_result['earth worm biomass'] = -2

    # microbial biomass
    if summary_dict['microbial biomass'] > 2:
        ev_result['microbial biomass'] = 2
    elif summary_dict['microbial biomass'] > 1:
        ev_result['microbial biomass'] = 1
    elif summary_dict['microbial biomass'] > -1:
        ev_result['microbial biomass'] = 0
    elif summary_dict['microbial biomass'] > -3:
        ev_result['microbial biomass'] = -1
    else:
        ev_result['microbial biomass'] = -2

    # microbial activity
    if summary_dict['microbial activity'] > 2:
        ev_result['microbial activity'] = 2
    elif summary_dict['microbial activity'] > 1:
        ev_result['microbial activity'] = 1
    elif summary_dict['microbial activity'] > -1:
        ev_result['microbial activity'] = 0
    elif summary_dict['microbial activity'] > -3:
        ev_result['microbial activity'] = -1
    else:
        ev_result['microbial activity'] = -2

    return ev_result


def read_aggregation_value(table, indicator1, indicator2, indicator3):
    """
    aggregate the single indicator values based on the aggregation tables
    
    Parameters
    ----------
    table : the correct aggregation lookup table
    indicator1 : indicator 1 to be aggregated
    indicator2 : indicator 2 to be aggregated
    indicator3 : indicator 3 to be aggregated

    Returns
    -------
    ev_aggregated_value : a single value for the aggregated indicator

    """
    ev_code = '|'.join(['',
                        str(indicator1),
                        str(indicator2),
                        str(indicator3),
                        ''
                        ])
    ev_code = ev_code.replace('0', '').replace('nan', '')
    ev_aggregated_value = table.loc[
        table['Code'] == ev_code,
        'Einzelbeurteilung'].values[0]
    ev_aggregated_value = to_number(ev_aggregated_value)
    return ev_aggregated_value


# %% input ====================================================================

c_ca_ha = inp.c_ca_ha  # crop area [ha]

# erosion [kg/ha/a] from SALCAerosion_field
fi_eros_mmpa = np.array(inp.fi_eros_mmpa)
fi_fia_ha = np.array(inp.fi_fia_ha)  # field area [ha]

# area-time (crop)
c_salcaprep = []
for i in inp.c_salcaprep:
    c_salcaprep.append(js.loads(i))
c_areatime = []
for j in c_salcaprep:
    c_areatime.append(j['c_areatime'])

# input from SALCAsoilquality_crop
sq_crop = []
for i in inp.c_sq_output:
    sq_crop.append(js.loads(i))

# crops are arable or grassland
c_is_arable = np.zeros(len(sq_crop))
c_is_grass = np.zeros(len(sq_crop))
c_tr_evaluation = np.zeros(len(sq_crop))  # evaluation of the treatments
c_graz_evaluation = np.zeros(len(sq_crop))  # evaluation of grazing
# fraction of crops with harvest residues supporting soil texture formation
c_soil_texture_hres_frac = np.zeros(len(sq_crop))
# cultural values (arable or grassland) of crops for soil texture stabilisation
c_crop_rotation_arable = np.zeros(len(sq_crop))
c_crop_rotation_grass = np.zeros(len(sq_crop))
# arabe or grassland with pH increase from lime application
c_pH_lime_arable = np.zeros(len(sq_crop))
c_pH_lime_grass = np.zeros(len(sq_crop))
# organic substance, stable and degradable applied on arable or grassland [kg]
c_org_subst_stable_kgpha = np.zeros(len(sq_crop))
c_org_subst_degradable_kgpha = np.zeros(len(sq_crop))
c_humus_balance_net_kg = np.zeros(len(sq_crop))  # humus balance net [kg]
c_humus_balance_gross_kgpha = np.zeros(len(sq_crop))  # humus balance gross [kg/ha]
c_humus_balance_area_ha = np.zeros(len(sq_crop))  # area assessed [ha]
# earth worm - protection - protective sowing
c_protective_sowi = np.zeros(len(sq_crop))
# earth worm - protection - cutting level of grassland areas
c_worm_protection_cutting_level = np.zeros(len(sq_crop))
# earth worm - chemical disturbance - evaluation of slurry applications
c_evaluation_slurry_grassland = np.zeros(len(sq_crop))
c_evaluation_slurry_arable = np.zeros(len(sq_crop))
# earth worm - chemical disturbance - evaluation of ppp applications
c_evaluation_ppp_grassland = np.zeros(len(sq_crop))
c_evaluation_ppp_arable = np.zeros(len(sq_crop))
# earth worm - physical disturbance
c_ew_phys_sum = np.zeros(len(sq_crop))
# time until threshold of organic pollutants is met (arable or grassland) [a]
c_ttt_grass_pcdd_pcdf_a = np.zeros(len(sq_crop))
c_ttt_grass_pah_a = np.zeros(len(sq_crop))
c_ttt_grass_pcb_a = np.zeros(len(sq_crop))
c_ttt_arable_pcdd_pcdf_a = np.zeros(len(sq_crop))
c_ttt_arable_pah_a = np.zeros(len(sq_crop))
c_ttt_arable_pcb_a = np.zeros(len(sq_crop))
# time until threshold of heavy metals is met (arable or grassland) [a]
c_ttt_grass_cd_a = np.zeros(len(sq_crop))
c_ttt_grass_cu_a = np.zeros(len(sq_crop))
c_ttt_grass_zn_a = np.zeros(len(sq_crop))
c_ttt_grass_pb_a = np.zeros(len(sq_crop))
c_ttt_grass_ni_a = np.zeros(len(sq_crop))
c_ttt_grass_cr_a = np.zeros(len(sq_crop))
c_ttt_grass_hg_a = np.zeros(len(sq_crop))
c_ttt_arable_cd_a = np.zeros(len(sq_crop))
c_ttt_arable_cu_a = np.zeros(len(sq_crop))
c_ttt_arable_zn_a = np.zeros(len(sq_crop))
c_ttt_arable_pb_a = np.zeros(len(sq_crop))
c_ttt_arable_ni_a = np.zeros(len(sq_crop))
c_ttt_arable_cr_a = np.zeros(len(sq_crop))
c_ttt_arable_hg_a = np.zeros(len(sq_crop))

# get the values for all crops per variable
for j, crop in enumerate(sq_crop):
    # crops are arable or grassland
    c_is_arable[j] = crop['c_is_arable']
    c_is_grass[j] = crop['c_is_grass']
    # evaluation of the treatments
    c_tr_evaluation[j] = crop['c_tr_evaluation']
    # evaluation of grazing
    try:
        c_graz_evaluation[j] = crop['c_graz_evaluation']
    except KeyError:
        c_graz_evaluation[j] = np.nan
    # fraction of crops with harvest residues supporting soil texture formation
    c_soil_texture_hres_frac[j] = crop['c_soil_texture_hres_frac']
    # cultural values (arable and grassland) of crops for soil texture stabilisation
    c_crop_rotation_arable[j] = crop['c_crop_rotation_arable']
    c_crop_rotation_grass[j] = crop['c_crop_rotation_grass']
    # arabe or grassland with pH increase from lime application
    c_pH_lime_arable[j] = crop['c_pH_lime_arable']
    c_pH_lime_grass[j] = crop['c_pH_lime_grass']
    # organic substance, stable and degradable applied on arable
    # and grassland [kg]
    c_org_subst_stable_kgpha[j] = crop['c_org_subst_stable_kgpha']
    c_org_subst_degradable_kgpha[j] = crop['c_org_subst_degradable_kgpha']
    # humus balance net [kg]
    c_humus_balance_net_kg[j] = crop['c_humus_balance_net_kg']
    # humus balance gross [kg/ha]
    c_humus_balance_gross_kgpha[j] = crop['c_humus_balance_gross_kgpha']
    # area assessed [ha]
    c_humus_balance_area_ha[j] = crop['c_humus_balance_area_ha']
    # earth worm - protection - protective sowing
    c_protective_sowi[j] = crop['c_protective_sowi']
    # earth worm - protection - cutting level of grassland areas
    c_worm_protection_cutting_level[j] = crop['c_worm_protection_cutting_level']
    # earth worm - chemical disturbance - evaluation of slurry applications
    c_evaluation_slurry_grassland[j] = crop['c_evaluation_slurry_grassland']
    c_evaluation_slurry_arable[j] = crop['c_evaluation_slurry_arable']
    # earth worm - chemical disturbance - evaluation of pesticide applications
    c_evaluation_ppp_grassland[j] = crop['c_evaluation_ppp_grassland']
    c_evaluation_ppp_arable[j] = crop['c_evaluation_ppp_arable']
    # earth worm - physical disturbance
    c_ew_phys_sum[j] = crop['c_ew_phys_sum']

    # time until threshold of organic pollutants is met (arable or grassland) [a]
    try:
        c_ttt_grass_pcdd_pcdf_a[j] = crop['c_ttt_grass_pcdd_pcdf_a']
        c_ttt_grass_pah_a[j] = crop['c_ttt_grass_pah_a']
        c_ttt_grass_pcb_a[j] = crop['c_ttt_grass_pcb_a']

        c_ttt_arable_pcdd_pcdf_a[j] = crop['c_ttt_arable_pcdd_pcdf_a']
        c_ttt_arable_pah_a[j] = crop['c_ttt_arable_pah_a']
        c_ttt_arable_pcb_a[j] = crop['c_ttt_arable_pcb_a']
    except KeyError:
        c_ttt_grass_pcdd_pcdf_a[j] = np.nan
        c_ttt_grass_pah_a[j] = np.nan
        c_ttt_grass_pcb_a[j] = np.nan

        c_ttt_arable_pcdd_pcdf_a[j] = np.nan
        c_ttt_arable_pah_a[j] = np.nan
        c_ttt_arable_pcb_a[j] = np.nan

    # time until threshold of heavy metals is met (arable or grassland) [a]
    c_ttt_grass_cd_a[j] = crop['c_ttt_grass_cd_a']
    c_ttt_grass_cu_a[j] = crop['c_ttt_grass_cu_a']
    c_ttt_grass_zn_a[j] = crop['c_ttt_grass_zn_a']
    c_ttt_grass_pb_a[j] = crop['c_ttt_grass_pb_a']
    c_ttt_grass_ni_a[j] = crop['c_ttt_grass_ni_a']
    c_ttt_grass_cr_a[j] = crop['c_ttt_grass_cr_a']
    c_ttt_grass_hg_a[j] = crop['c_ttt_grass_hg_a']

    c_ttt_arable_cd_a[j] = crop['c_ttt_arable_cd_a']
    c_ttt_arable_cu_a[j] = crop['c_ttt_arable_cu_a']
    c_ttt_arable_zn_a[j] = crop['c_ttt_arable_zn_a']
    c_ttt_arable_pb_a[j] = crop['c_ttt_arable_pb_a']
    c_ttt_arable_ni_a[j] = crop['c_ttt_arable_ni_a']
    c_ttt_arable_cr_a[j] = crop['c_ttt_arable_cr_a']
    c_ttt_arable_hg_a[j] = crop['c_ttt_arable_hg_a']

# %% calculation ==============================================================

# sum of area-time for arable and grassland areas
f_areatime_arable = 0
f_areatime_grass = 0
for i, areatime in enumerate(c_areatime):
    if c_is_arable[i]:
        f_areatime_arable += areatime
    elif c_is_grass[i]:
        f_areatime_grass += areatime

if f_areatime_arable != 0:
    # weight for arable areas
    weights_arable = np.multiply(
        np.divide(c_areatime, f_areatime_arable), c_is_arable)

    # aggregate crop values on farm level
    f_soil_texture_stabilisation_arable = np.sum(np.multiply(
        c_crop_rotation_arable, weights_arable))
    f_soil_texture_formation_arable = np.sum(np.multiply(
        c_soil_texture_hres_frac, weights_arable))
    # crops without humus balance are not assessed (np.nansum = nan is ignored)
    f_humus_balance_kgpha = np.nansum(np.multiply(
        c_humus_balance_gross_kgpha, weights_arable))
    f_humus_balance_area_ha = np.nansum(c_humus_balance_area_ha)  # area assessed
    f_ew_phys_protection_arable = np.sum(np.multiply(
        c_protective_sowi, weights_arable))
    f_ew_chem_arable = np.sum(np.multiply(
        c_evaluation_slurry_arable, weights_arable))
    f_ew_chem_ppp_arable = np.sum(np.multiply(
        c_evaluation_ppp_arable, weights_arable))
    # sum damage to microorganisms by PPP in relation to time and crop/field size
    f_mb_chem_ppp_arable = np.sum(np.multiply(
        c_evaluation_ppp_arable, weights_arable))
    # organic substance [kg/ha]
    f_org_subst_stable_arable_kgpha = np.sum(np.multiply(
        c_org_subst_stable_kgpha, weights_arable))
    f_org_subst_degr_arable_kgpha = np.sum(np.multiply(
        c_org_subst_degradable_kgpha, weights_arable))

    f_pH_lime_arable = np.sum(np.multiply(c_pH_lime_arable, weights_arable))
    f_ew_phys_sum = np.sum(np.multiply(c_ew_phys_sum, weights_arable))

    # weighted average without considering NaNs
    # assumption that average conditions also apply to missing cases
    # np.nan if all values are missing
    f_ttt_arable_pcdd_pcdf_a = np.ma.average(
        np.ma.masked_array(c_ttt_arable_pcdd_pcdf_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_arable_pcdd_pcdf_a]),
        weights = weights_arable)
    if f_ttt_arable_pcdd_pcdf_a is np.ma.masked:
        f_ttt_arable_pcdd_pcdf_a = np.nan
    f_ttt_arable_pah_a = np.ma.average(
        np.ma.masked_array(c_ttt_arable_pah_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_arable_pah_a]),
        weights = weights_arable)
    if f_ttt_arable_pah_a is np.ma.masked:
        f_ttt_arable_pah_a = np.nan
    f_ttt_arable_pcb_a = np.ma.average(
        np.ma.masked_array(c_ttt_arable_pcb_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_arable_pcb_a]),
        weights = weights_arable)
    if f_ttt_arable_pcb_a is np.ma.masked:
        f_ttt_arable_pcb_a = np.nan

    f_ttt_arable_cd_a = np.sum(np.multiply(c_ttt_arable_cd_a, weights_arable))
    f_ttt_arable_cu_a = np.sum(np.multiply(c_ttt_arable_cu_a, weights_arable))
    f_ttt_arable_zn_a = np.sum(np.multiply(c_ttt_arable_zn_a, weights_arable))
    f_ttt_arable_pb_a = np.sum(np.multiply(c_ttt_arable_pb_a, weights_arable))
    f_ttt_arable_ni_a = np.sum(np.multiply(c_ttt_arable_ni_a, weights_arable))
    f_ttt_arable_cr_a = np.sum(np.multiply(c_ttt_arable_cr_a, weights_arable))
    f_ttt_arable_hg_a = np.sum(np.multiply(c_ttt_arable_hg_a, weights_arable))

    f_tr_evaluation_arable = np.sum(np.multiply(c_tr_evaluation, weights_arable))

if f_areatime_grass != 0:
    # weight for grassland areas
    weights_grass = np.multiply(
        np.divide(c_areatime, f_areatime_grass), c_is_grass)

    # aggregate crop values on farm level
    f_soil_texture_stabilisation_grass = np.sum(np.multiply(
        c_crop_rotation_grass, weights_grass))
    f_soil_texture_formation_grass = np.sum(np.multiply(
        c_soil_texture_hres_frac, weights_grass))
    f_ew_phys_protection_grass = np.sum(np.multiply(
        c_worm_protection_cutting_level, weights_grass))
    f_ew_chem_grass = np.sum(np.multiply(
        c_evaluation_slurry_grassland, weights_grass))
    f_ew_chem_ppp_grass = np.sum(np.multiply(
        c_evaluation_ppp_grassland, weights_grass))
    # sum damage to microorganisms by PPP in relation to time and crop/field size
    f_mb_chem_ppp_grass = np.sum(np.multiply(
        c_evaluation_ppp_grassland, weights_grass))
    # organic substance [kg/ha]
    f_org_subst_stable_grass_kgpha = np.sum(np.multiply(
        c_org_subst_stable_kgpha, weights_grass))
    f_org_subst_degr_grass_kgpha = np.sum(np.multiply(
        c_org_subst_degradable_kgpha, weights_grass))

    f_pH_lime_grass = np.sum(np.multiply(c_pH_lime_grass, weights_grass))

    # weighted average without considering NaNs
    # assumption that average conditions also apply to missing cases
    # np.nan if all values are missing
    f_ttt_grass_pcdd_pcdf_a = np.ma.average(
        np.ma.masked_array(c_ttt_grass_pcdd_pcdf_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_grass_pcdd_pcdf_a]),
        weights = weights_arable)
    if f_ttt_grass_pcdd_pcdf_a is np.ma.masked:
        f_ttt_grass_pcdd_pcdf_a = np.nan
    f_ttt_grass_pah_a = np.ma.average(
        np.ma.masked_array(c_ttt_grass_pah_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_grass_pah_a]),
        weights = weights_arable)
    if f_ttt_grass_pah_a is np.ma.masked:
        f_ttt_grass_pah_a = np.nan
    f_ttt_grass_pcb_a = np.ma.average(
        np.ma.masked_array(c_ttt_grass_pcb_a,
                           mask=[1 if np.isnan(x) else 0 for x in
                                 c_ttt_grass_pcb_a]),
        weights = weights_arable)
    if f_ttt_grass_pcb_a is np.ma.masked:
        f_ttt_grass_pcb_a = np.nan

    f_ttt_grass_cd_a = np.sum(np.multiply(c_ttt_grass_cd_a, weights_grass))
    f_ttt_grass_cu_a = np.sum(np.multiply(c_ttt_grass_cu_a, weights_grass))
    f_ttt_grass_zn_a = np.sum(np.multiply(c_ttt_grass_zn_a, weights_grass))
    f_ttt_grass_pb_a = np.sum(np.multiply(c_ttt_grass_pb_a, weights_grass))
    f_ttt_grass_ni_a = np.sum(np.multiply(c_ttt_grass_ni_a, weights_grass))
    f_ttt_grass_cr_a = np.sum(np.multiply(c_ttt_grass_cr_a, weights_grass))
    f_ttt_grass_hg_a = np.sum(np.multiply(c_ttt_grass_hg_a, weights_grass))

    f_tr_evaluation_grass = np.sum(np.multiply(c_tr_evaluation, weights_grass))
    f_graz_evaluation = np.sum(np.multiply(c_graz_evaluation, weights_grass))

f_erosion_mmpa = np.sum(np.multiply(fi_eros_mmpa, fi_fia_ha/np.sum(fi_fia_ha)))

# %% impact assessment grassland ==============================================

if f_areatime_grass != 0: # assessment only if the farm has grassland
    # input variables: (impact assessment, derived from)
    # erosion_mmpa, f_erosion_mmpa
    # tr_evaluation, f_tr_evaluation_grass
    # grazing
    # st_stab, f_soil_texture_stabilisation_grass
    # st_form, f_soil_texture_formation_grass
    # pH_indicator, f_pH_lime_grass
    # org_stable, f_org_subst_stable_grass_kgpha
    # org_degrad, f_org_subst_degr_grass_kgpha
    # pcdd_pcdf_a, f_ttt_grass_pcdd_pcdf_a
    # pah_a, f_ttt_grass_pah_a
    # pcb_a, f_ttt_grass_pcb_a
    # cd_a, f_ttt_grass_cd_a
    # cu_a, f_ttt_grass_cu_a
    # zn_a, f_ttt_grass_zn_a
    # pb_a, f_ttt_grass_pb_a
    # ni_a, f_ttt_grass_ni_a
    # cr_a, f_ttt_grass_cr_a
    # hg_a, f_ttt_grass_hg_a
    # ew_slurry, f_ew_chem_grass
    # ew_ppp
    # ew_physical, f_ew_phys_protection_grass
    # ew_cult, f_soil_texture_stabilisation_grass
    # mb_ppp

    # impact classes
    # erosion
    erosion_mmpa = f_erosion_mmpa
    if erosion_mmpa < 1.2:
        ev_erosion = 0
    elif erosion_mmpa < 9.6:
        ev_erosion = -1
    else:
        ev_erosion = -2
    # treatment evaluation
    ev_treatments = f_tr_evaluation_grass
    # grazing
    if not np.isnan(f_graz_evaluation):
        ev_grazing = f_graz_evaluation
    else:
        ev_grazing = 0
        w.warn("Grazing has not been evaluated.")
        stderr.flush()  # show warning immediately
    # soil texture stabilisation
    st_stab = f_soil_texture_stabilisation_grass
    if st_stab > 0.7:
        ev_st_stab = 2
    elif st_stab > 0.4:
        ev_st_stab = 1
    else:
        ev_st_stab = 0
    # soil texture formation
    st_form = f_soil_texture_formation_grass
    if st_form > 0.3:
        ev_st_form = 1
    else:
        ev_st_form = 0
    # pH value
    pH_indicator = f_pH_lime_grass
    if pH_indicator > 0.8:
        ev_pH = 1
    else:
        ev_pH = 0
    # organic substance
    org_stable = f_org_subst_stable_grass_kgpha
    if org_stable > 1800:
        ev_org_stable = 1
    else:
        ev_org_stable = 0
    org_degrad = f_org_subst_degr_grass_kgpha
    if org_degrad > 1500:
        ev_org_degrad = 1
    else:
        ev_org_degrad = 0

    # organic pollutants
    # omit missing values
    f_ttt_grass_op_a = [x for x in [f_ttt_grass_pcdd_pcdf_a,
                                     f_ttt_grass_pah_a,
                                     f_ttt_grass_pah_a] if not np.isnan(x)]
    # consider only the shortest time
    if not f_ttt_grass_op_a:  # empty list
        f_ttt_grass_op_a = np.nan
    else:
        f_ttt_grass_op_a = min(f_ttt_grass_op_a)
    # categorize
    if f_ttt_grass_op_a > 300:
        ev_op = 0
    elif f_ttt_grass_op_a >= 30:
        ev_op = -1
    elif f_ttt_grass_op_a < 30:
        ev_op = -2
    else:
        ev_op = np.nan

    # heavy metals
    # consider only the shortest time
    f_ttt_grass_hm_a = min([f_ttt_grass_cd_a,
                            f_ttt_grass_cu_a,
                            f_ttt_grass_zn_a,
                            f_ttt_grass_pb_a,
                            f_ttt_grass_ni_a,
                            f_ttt_grass_cr_a,
                            f_ttt_grass_hg_a])
    # categorize
    if f_ttt_grass_hm_a > 300:
        ev_hm = 0
    elif f_ttt_grass_hm_a >= 30:
        ev_hm = -1
    else:
        ev_hm = -2

    # earthworm chemical disturbance
    ew_slurry = f_ew_chem_grass
    ew_ppp = f_ew_chem_ppp_grass
    if ew_slurry < -0.5:
        ev_ew_slurry = -1
    else:
        ev_ew_slurry = 0
    if ew_ppp < -0.33:
        ev_ew_ppp = -1
    else:
        ev_ew_ppp = 0
    # earthworm physical protection
    # positive influence of cutting level > 8cm on >50% of the grassland area
    ew_physical = f_ew_phys_protection_grass
    if ew_physical > 0.5:
        ev_ew_phys = 1
    else:
        ev_ew_phys = 0
    # earthworm cultivation
    ew_cult = f_soil_texture_stabilisation_grass
    if ew_cult > 0.7:
        ev_ew_cult = 1
    else:
        ev_ew_cult = 0
    # microbial biomass chemical disturbance
    mb_ppp = f_mb_chem_ppp_grass
    if mb_ppp <- 0.33:
        ev_mp_ppp = -1
    else:
        ev_mp_ppp = 0

    # indicators (soil properties) ============================================

    # rooting depth
    # evaluation rooting depth (e)
    e_weight_erosion = 1
    ev_root_depth_grass = ev_erosion * e_weight_erosion

    # large pores (lp)
    lp_weight_treatment = 1
    lp_weight_grazing = 0.5
    lp_weight_st_stab = 0.5
    lp_weight_st_form = 0
    lp_weight_pH = 0.5
    lp_weight_org_stable = 0.5
    # soil texture disturbance
    lp_dist_grass = (ev_treatments*lp_weight_treatment
                     + ev_grazing*lp_weight_grazing)
    # soil texture improvement
    lp_impr_grass = (ev_st_stab*lp_weight_st_stab
                     + ev_st_form*lp_weight_st_form
                     + ev_pH*lp_weight_pH
                     + ev_org_stable*lp_weight_org_stable)
    # soil texture balance
    lp_balance_grass = lp_impr_grass + lp_dist_grass

    # soil texture stability (sts)
    sts_weight_treatment = 1
    sts_weight_grazing = 0.5
    sts_weight_st_stab = 0.5
    sts_weight_st_form = 0
    sts_weight_pH = 0.5
    sts_weight_org_stable = 0.5
    # soil texture disturbance
    sts_dist_grass = (ev_treatments*sts_weight_treatment
                      + ev_grazing*sts_weight_grazing)
    # soil texture improvement
    sts_impr_grass = (ev_st_stab*sts_weight_st_stab
                      + ev_st_form*sts_weight_st_form
                      + ev_pH*sts_weight_pH
                      + ev_org_stable*sts_weight_org_stable)
    # soil texture balance
    sts_balance_grass = sts_impr_grass + sts_dist_grass

    # organic pollutants (op)
    op_weight_op = 1
    op_balance_grass = ev_op*op_weight_op

    # heavy metal content (hm)
    hm_weight_hm = 1
    hm_balance_grass = ev_hm*hm_weight_hm

    # earthworm biomass (ewb)
    ewb_weight_ew_slurry = 1
    ewb_weight_ew_ppp = 2
    ewb_weight_ew_cult = 1
    ewb_weight_pH = 1
    ewb_weight_org_stable = 0.5
    ewb_weight_ew_phys = 0.5
    # earthworm disturbance
    ewb_dist_grass = (ev_ew_slurry*ewb_weight_ew_slurry
                      + ev_ew_ppp*ewb_weight_ew_ppp)
    # earthworm support
    ewb_impr_grass = (ev_ew_cult*ewb_weight_ew_cult
                      + ev_pH*ewb_weight_pH
                      + ev_org_stable*ewb_weight_org_stable
                      + ev_ew_phys*ewb_weight_ew_phys)
    # earthworm biomass balance
    ewb_balance_grass = ewb_impr_grass + ewb_dist_grass

    # intermediate step for microbes (im)
    # large pores
    if lp_balance_grass < -3:
        im_lp = -2
    elif lp_balance_grass < -1:
        im_lp = -1
    else:
        im_lp = 0

    # microbal biomass (mb)
    mb_weight_mb_ppp = 0.5
    mb_weight_lp = 1
    mb_weight_hm = 1
    mb_weight_op = 1
    mb_weight_pH = 1
    mb_weight_org_stable = 1
    # microbial biomass disturbance
    if not np.isnan(op_balance_grass):
        mb_dist_grass = (ev_mp_ppp*mb_weight_mb_ppp
                         + im_lp*mb_weight_lp
                         + hm_balance_grass*mb_weight_hm
                         + op_balance_grass*mb_weight_op)
    else:
        mb_dist_grass = (ev_mp_ppp*mb_weight_mb_ppp
                         + im_lp*mb_weight_lp
                         + hm_balance_grass*mb_weight_hm)
    # microbial biomass improvement
    mb_impr_grass = (ev_pH*mb_weight_pH
                     + ev_org_stable*mb_weight_org_stable)
    # microbial biomass balance
    mb_balance_grass = mb_impr_grass + mb_dist_grass

    # microbal activity (ma)
    ma_weight_mb_ppp = 0.5
    ma_weight_lp = 1
    ma_weight_hm = 1
    ma_weight_op = 1
    ma_weight_pH = 1
    ma_weight_org_stable = 1
    ma_weight_org_degrad = 0.5
    if not np.isnan(op_balance_grass):
        ma_dist_grass = (ev_mp_ppp*ma_weight_mb_ppp
                         + im_lp*ma_weight_lp
                         + hm_balance_grass*ma_weight_hm
                         + op_balance_grass*ma_weight_op)
    else:
        ma_dist_grass = (ev_mp_ppp*ma_weight_mb_ppp
                         + im_lp*ma_weight_lp
                         + hm_balance_grass*ma_weight_hm)
    # microbial biomass improvement
    ma_impr_grass = (ev_pH*mb_weight_pH
                     + ev_org_stable*ma_weight_org_stable
                     + ev_org_degrad*ma_weight_org_degrad)
    # microbial biomass balance
    ma_balance_grass = ma_impr_grass + ma_dist_grass

    # summary
    ia_grass = {'rooting depth': ev_root_depth_grass,
                'large pores': lp_balance_grass,
                'soil texture stability': sts_balance_grass,
                'organic pollutants': op_balance_grass,
                'heavy metal content': hm_balance_grass,
                'earth worm biomass': ewb_balance_grass,
                'microbial biomass': mb_balance_grass,
                'microbial activity': ma_balance_grass
                }

# %% impact assessment arable area ============================================

if f_areatime_arable != 0: # assessment only if the farm has arable area
    # input variables: (impact assessment, derived from)
    # erosion_mmpa, f_erosion_mmpa
    # tr_evaluation, f_tr_evaluation_arable
    # grazing
    # st_stab, f_soil_texture_stabilisation_arable
    # st_form, f_soil_texture_formation_arable
    # pH_indicator, f_pH_lime_arable
    # org_stable, f_org_subst_stable_arable_kgpha
    # org_degrad, f_org_subst_degr_arable_kgpha
    # humus_kgpha, f_humus_balance_kgpha
    # pcdd_pcdf_a, f_ttt_arable_pcdd_pcdf_a
    # pah_a, f_ttt_arable_pah_a
    # pcb_a, f_ttt_arable_pcb_a
    # cd_a, f_ttt_arable_cd_a
    # cu_a, f_ttt_arable_cu_a
    # zn_a, f_ttt_arable_zn_a
    # pb_a, f_ttt_arable_pb_a
    # ni_a, f_ttt_arable_ni_a
    # cr_a, f_ttt_arable_cr_a
    # hg_a, f_ttt_arable_hg_a
    # ew_phys_prot, f_ew_phys_protection_arable
    # ew_phys_dist, f_ew_phys_sum
    # ew_slurry, f_ew_chem_arable
    # ew_ppp
    # ew_cult, f_soil_texture_stabilisation_arable
    # mb_ppp

    # impact classes
    # erosion
    erosion_mmpa = f_erosion_mmpa
    if erosion_mmpa < 1.2:
        ev_erosion = 0
    elif erosion_mmpa < 9.6:
        ev_erosion = -1
    else:
        ev_erosion = -2
    # treatment evaluation
    ev_treatments = f_tr_evaluation_arable
    # evaluation grazing, not relevant to arable land
    ev_grazing = 0
    # soil texture stabilisation
    st_stab = f_soil_texture_stabilisation_arable
    if st_stab > 0.7:
        ev_st_stab = 2
    elif st_stab > 0.4:
        ev_st_stab = 1
    else:
        ev_st_stab = 0
    # soil texture formation
    st_form = f_soil_texture_formation_arable
    if st_form > 0.3:
        ev_st_form = 1
    else:
        ev_st_form = 0
    # pH value
    pH_indicator = f_pH_lime_arable
    if pH_indicator > 0.8:
        ev_pH = 1
    else:
        ev_pH = 0
    # organic substance
    org_stable = f_org_subst_stable_arable_kgpha
    if org_stable > 1800:
        ev_org_stable = 1
    else:
        ev_org_stable = 0
    org_degrad = f_org_subst_degr_arable_kgpha
    if org_degrad > 1500:
        ev_org_degrad = 1
    else:
        ev_org_degrad = 0
    # humus balance
    humus_kgpha = f_humus_balance_kgpha
    if humus_kgpha < -400:
        ev_humus = -2
    elif humus_kgpha < -200:
        ev_humus = -1
    elif humus_kgpha < 200:
        ev_humus = 0
    else:
        ev_humus = 1

    # organic pollutants
    # omit missing values
    f_ttt_arable_op_a = [x for x in [f_ttt_arable_pcdd_pcdf_a,
                                     f_ttt_arable_pah_a,
                                     f_ttt_arable_pcb_a] if not np.isnan(x)]
    # consider only the shortest time
    if not f_ttt_arable_op_a:  # empty list
        f_ttt_arable_op_a = np.nan
    else:
        f_ttt_arable_op_a = min(f_ttt_arable_op_a)
    # categorize
    if f_ttt_arable_op_a > 300:
        ev_op = 0
    elif f_ttt_arable_op_a >= 30:
        ev_op = -1
    elif f_ttt_arable_op_a < 30:
        ev_op = -2
    else:
        ev_op = np.nan

    # heavy metals
    # consider only the shortest time
    f_ttt_arable_hm_a = min([f_ttt_arable_cd_a,
                             f_ttt_arable_cu_a,
                             f_ttt_arable_zn_a,
                             f_ttt_arable_pb_a,
                             f_ttt_arable_ni_a,
                             f_ttt_arable_cr_a,
                             f_ttt_arable_hg_a])
    # categorize
    if f_ttt_arable_hm_a > 300:
        ev_hm = 0
    elif f_ttt_arable_hm_a >= 30:
        ev_hm = -1
    else:
        ev_hm = -2

    # earthworm physical protection
    ew_phys_prot = f_ew_phys_protection_arable
    if ew_phys_prot > 0.66:
        ev_ew_phys_prot = 1
    else:
        ev_ew_phys_prot = 0
    # earthworm physical disturbance
    ew_phys_dist = f_ew_phys_sum
    if ew_phys_dist > 1:
        ev_ew_phys_dist = -1
    else:
        ev_ew_phys_dist = 0
    # earthworm chemical disturbance
    ew_slurry = f_ew_chem_arable
    ew_ppp = f_ew_chem_ppp_arable
    if ew_slurry < -0.5:
        ev_ew_slurry = -1
    else:
        ev_ew_slurry = 0
    if ew_ppp < -0.33:
        ev_ew_ppp = -1
    else:
        ev_ew_ppp = 0
    # earthworm cultivation
    ew_cult = f_soil_texture_stabilisation_arable
    if ew_cult > 0.7:
        ev_ew_cult = 1
    else:
        ev_ew_cult = 0
    # microbial biomass chemical disturbance
    mb_ppp = f_mb_chem_ppp_arable
    if mb_ppp < -0.33:
        ev_mp_ppp = -1
    else:
        ev_mp_ppp = 0

    # indicators (soil properties) ============================================

    # rooting depth
    # evaluation rooting depth (e)
    e_weight_erosion = 1
    ev_root_depth_arable = ev_erosion * e_weight_erosion

    # large pores (lp)
    lp_weight_treatment = 1
    lp_weight_st_stab = 1
    lp_weight_st_form = 0.33
    lp_weight_pH = 0.33
    lp_weight_org_stable = 0.33
    # soil texture disturbance
    lp_dist_arable = ev_treatments*lp_weight_treatment
    # soil texture improvement
    lp_impr_arable = (ev_st_stab*lp_weight_st_stab
                      + ev_st_form*lp_weight_st_form
                      + ev_pH*lp_weight_pH
                      + ev_org_stable*lp_weight_org_stable)
    # soil texture balance
    lp_balance_arable = lp_impr_arable + lp_dist_arable

    # soil texture stability (sts)
    sts_weight_treatment = 1
    sts_weight_grazing = 0
    sts_weight_st_stab = 1
    sts_weight_st_form = 0.33
    sts_weight_pH = 0.33
    sts_weight_org_stable = 0.33
    sts_weight_humus = 2
    # soil texture disturbance
    sts_dist_arable = (ev_treatments*sts_weight_treatment
                       + ev_grazing*sts_weight_grazing)
    # soil texture improvement
    sts_impr_arable = (ev_st_stab*sts_weight_st_stab
                       + ev_st_form*sts_weight_st_form
                       + ev_pH*sts_weight_pH
                       + ev_org_stable*sts_weight_org_stable
                       * ev_humus*sts_weight_humus)
    # soil texture balance
    sts_balance_arable = sts_impr_arable + sts_dist_arable

    # Corg content (coc)
    coc_weight_humus = 1
    coc_balance = ev_humus*coc_weight_humus

    # organic pollutants (op)
    op_weight_op = 1
    op_balance_arable = ev_op*op_weight_op

    # heavy metal content (hm)
    hm_weight_hm = 1
    hm_balance_arable = ev_hm*hm_weight_hm

    # earthworm biomass (ewb)
    ewb_weight_ew_phys_dist = 2
    ewb_weight_ew_slurry = 1
    ewb_weight_ew_ppp = 2
    ewb_weight_ew_cult = 1
    ewb_weight_ew_phys_prot = 2
    ewb_weight_pH = 1
    ewb_weight_humus = 1
    ewb_weight_org_stable = 1
    # earthworm disturbance
    ewb_dist_arable = (ev_ew_phys_dist*ewb_weight_ew_phys_dist
                       + ev_ew_slurry*ewb_weight_ew_slurry
                       + ev_ew_ppp*ewb_weight_ew_ppp)
    # earthworm support
    ewb_impr_arable = (ev_ew_cult*ewb_weight_ew_cult
                       + ev_ew_phys_prot*ewb_weight_ew_phys_prot
                       + ev_pH*ewb_weight_pH
                       + ev_org_stable*ewb_weight_org_stable
                       + ev_humus*ewb_weight_humus)
    # earthworm biomass balance
    ewb_balance_arable = ewb_impr_arable + ewb_dist_arable

    # intermediate step for microbes (im)
    # large pores
    if lp_balance_arable < -3:
        im_lp = -2
    elif lp_balance_arable < -1:
        im_lp = -1
    else:
        im_lp = 0

    # microbal biomass (mb)
    mb_weight_mb_ppp = 0.5
    mb_weight_lp = 1
    mb_weight_hm = 1
    mb_weight_op = 1
    mb_weight_pH = 1
    mb_weight_org_stable = 1
    mp_weight_humus = 1
    # microbial biomass disturbance
    if not np.isnan(op_balance_arable):
        mb_dist_arable = (ev_mp_ppp*mb_weight_mb_ppp
                          + im_lp*mb_weight_lp
                          + hm_balance_arable*mb_weight_hm
                          + op_balance_arable*mb_weight_op)
    else:
        mb_dist_arable = (ev_mp_ppp*mb_weight_mb_ppp
                          + im_lp*mb_weight_lp
                          + hm_balance_arable*mb_weight_hm)
    # microbial biomass improvement
    mb_impr_arable = (ev_pH*mb_weight_pH
                      + ev_org_stable*mb_weight_org_stable
                      + ev_humus*mp_weight_humus)
    # microbial biomass balance
    mb_balance_arable = mb_impr_arable + mb_dist_arable

    # microbal activity (ma)
    ma_weight_mb_ppp = 0.5
    ma_weight_lp = 1
    ma_weight_hm = 1
    ma_weight_op = 1
    ma_weight_pH = 1
    ma_weight_org_stable = 1
    ma_weight_humus = 1
    ma_weight_org_degrad = 0.5
    if not np.isnan(op_balance_arable):
        ma_dist_arable = (ev_mp_ppp*ma_weight_mb_ppp
                          + im_lp*ma_weight_lp
                          + hm_balance_arable*ma_weight_hm
                          + op_balance_arable*ma_weight_op)
    else:
        ma_dist_arable = (ev_mp_ppp*ma_weight_mb_ppp
                          + im_lp*ma_weight_lp
                          + hm_balance_arable*ma_weight_hm)
    # microbial activity improvement
    ma_impr_arable = (ev_pH*mb_weight_pH
                      + ev_org_stable*ma_weight_org_stable
                      + ev_humus*ma_weight_humus
                      + ev_org_degrad*ma_weight_org_degrad)
    # microbial activity balance
    ma_balance_arable = ma_impr_arable + ma_dist_arable

    # summary
    ia_arable = {'rooting depth': ev_root_depth_arable,
                 'large pores': lp_balance_arable,
                 'soil texture stability': sts_balance_arable,
                 'Corg content': coc_balance,
                 'organic pollutants': op_balance_arable,
                 'heavy metal content': hm_balance_arable,
                 'earth worm biomass': ewb_balance_arable,
                 'microbial biomass': mb_balance_arable,
                 'microbial activity': ma_balance_arable
                 }

# %% evaluation results =======================================================

if f_areatime_arable != 0:
    ia_arable_result = result_evaluation(ia_arable)
else:
    ia_arable_result = {'rooting depth': 'nan',
                        'large pores': 'nan',
                        'soil texture stability': 'nan',
                        'Corg content': 'nan',
                        'organic pollutants': 'nan',
                        'heavy metal content': 'nan',
                        'earth worm biomass': 'nan',
                        'microbial biomass': 'nan',
                        'microbial activity': 'nan'}
if f_areatime_grass != 0:
    ia_grass_result = result_evaluation(ia_grass)
else:
    ia_grass_result = {'rooting depth': 'nan',
                       'large pores': 'nan',
                       'soil texture stability': 'nan',
                       'organic pollutants': 'nan',
                       'heavy metal content': 'nan',
                       'earth worm biomass': 'nan',
                       'microbial biomass': 'nan',
                       'microbial activity': 'nan'}

# %% aggregation ==============================================================

# %%% load tables

if f_areatime_arable != 0:
    agr_arable_phys = read_table('SQaggregation_arable_phys.csv')
    agr_arable_chem = read_table('SQaggregation_arable_chem.csv')
    agr_arable_bio = read_table('SQaggregation_arable_bio.csv')
    agr_arable_combined = read_table('SQaggregation_arable_combined.csv')
if f_areatime_grass != 0:
    agr_grass_phys = read_table('SQaggregation_grass_phys.csv')
    agr_grass_chem = read_table('SQaggregation_grass_chem.csv')
    agr_grass_bio = read_table('SQaggregation_grass_bio.csv')
    agr_grass_combined = read_table('SQaggregation_grass_combined.csv')

# %%% aggregation arable land

if f_areatime_arable != 0:
    ev_arable_phys = read_aggregation_value(agr_arable_phys,
                                            ia_arable_result['rooting depth'],
                                            ia_arable_result['large pores'],
                                            ia_arable_result['soil texture stability'])
    ev_arable_chem = read_aggregation_value(agr_arable_chem,
                                            ia_arable_result['Corg content'],
                                            ia_arable_result['heavy metal content'],
                                            ia_arable_result['organic pollutants'])
    ev_arable_bio = read_aggregation_value(agr_arable_bio,
                                            ia_arable_result['earth worm biomass'],
                                            ia_arable_result['microbial biomass'],
                                            ia_arable_result['microbial activity'])
    ev_arable_combined = read_aggregation_value(agr_arable_combined,
                                            ev_arable_phys,
                                            ev_arable_chem,
                                            ev_arable_bio)

# %%% aggregation grassland

if f_areatime_grass != 0:
    ev_grass_phys = read_aggregation_value(agr_grass_phys,
                                           ia_grass_result['rooting depth'],
                                           ia_grass_result['large pores'],
                                           ia_grass_result['soil texture stability'])
    ev_grass_chem = read_aggregation_value(agr_grass_chem,
                                           int(0),  # Corg not evaluated for grassland
                                           ia_grass_result['heavy metal content'],
                                           ia_grass_result['organic pollutants'])
    ev_grass_bio = read_aggregation_value(agr_grass_bio,
                                          ia_grass_result['earth worm biomass'],
                                          ia_grass_result['microbial biomass'],
                                          ia_grass_result['microbial activity'])
    ev_grass_combined = read_aggregation_value(agr_grass_combined,
                                               ev_grass_phys,
                                               ev_grass_chem,
                                               ev_grass_bio)

# %% combined evaluation farm =================================================

if f_areatime_arable == 0:
    ev_combined = ev_grass_combined
if f_areatime_grass == 0:
    ev_combined = ev_arable_combined
if f_areatime_arable != 0 and f_areatime_grass != 0:
    ev_combined = ((f_areatime_arable/(f_areatime_grass+f_areatime_arable)*ev_arable_combined)
                   + (f_areatime_grass/(f_areatime_grass+f_areatime_arable)*ev_grass_combined))

if f_areatime_arable != 0:
    logging.info('Impact assessment arable land:')
    logging.info(ia_arable_result)
    logging.info('')
    logging.info('Evaluation arable land: %f', ev_arable_combined)
    logging.info('')

    logging.info('Humus balance farm: %f kg/ha', f_humus_balance_kgpha)
    logging.info('Humus balance, assessed area: %f ha', f_humus_balance_area_ha)
    logging.info('(arable land, excluding certain vegetables and few other crops)')
if f_areatime_grass != 0:
    logging.info('')
    logging.info('Impact assessment grassland:')
    logging.info(ia_grass_result)
    logging.info('')
    logging.info('Evaluation grassland: %f', ev_grass_combined)
logging.info('')
logging.info('Evaluation farm: %f', ev_combined)

# %% calculation of SALCA-SQ result in LANCA-pts equivalents ==================

# SQ result calculated in LANCA point equivalents (unit = [Pts/m2a])
# corresponds to the LANCA CF [Pts/m2a] that is used for land use [m2a] evaluation
# rversed the scale so that -2 results in the highest amount of sq_lanca_points
# and +2 results in the lowest values to fit with the LANCA method
sq_lanca_points = (ev_combined * -1 + 2.005994) / 0.022185
f_sq_result = sq_lanca_points * np.sum(c_areatime) * 10000 # c_areatime in ha*a converted to m2*a

# %% output ===================================================================

# evaluation results distributed into 5 variables depending on the aggregation tier
tier2_dict_arable = {}
tier2_dict_grass = {}
if f_areatime_arable != 0:
    tier2_dict_arable['ev_arable_phys'] = ev_arable_phys
    tier2_dict_arable['ev_arable_chem'] = ev_arable_chem
    tier2_dict_arable['ev_arable_bio'] = ev_arable_bio
    tier2_dict_arable['ev_arable_combined'] = ev_arable_combined
else:
    tier2_dict_arable['ev_arable_phys'] = 'nan'
    tier2_dict_arable['ev_arable_chem'] = 'nan'
    tier2_dict_arable['ev_arable_bio'] = 'nan'
    tier2_dict_arable['ev_arable_combined'] = 'nan'
if f_areatime_grass != 0:
    tier2_dict_grass['ev_grass_phys'] = ev_grass_phys
    tier2_dict_grass['ev_grass_chem'] = ev_grass_chem
    tier2_dict_grass['ev_grass_bio'] = ev_grass_bio
    tier2_dict_grass['ev_grass_combined'] = ev_grass_combined
else:
    tier2_dict_grass['ev_grass_phys'] = 'nan'
    tier2_dict_grass['ev_grass_chem'] = 'nan'
    tier2_dict_grass['ev_grass_bio'] = 'nan'
    tier2_dict_grass['ev_grass_combined'] = 'nan'

out.f_sq_arable_tier1 = js.dumps(ia_arable_result)
out.f_sq_arable_tier2 = js.dumps(tier2_dict_arable)
out.f_sq_grass_tier1 = js.dumps(ia_grass_result)
out.f_sq_grass_tier2 = js.dumps(tier2_dict_grass)
out.f_sq_eval = ev_combined

out.f_sq_result = f_sq_result  # SALCA-SQ result in points

# %% end sequence =============================================================

logging.info('End Start SALCAsoilquality farm')
end = dt.datetime.now(tz=None)
logging.info('End time: %s', end)

diff = end - start
logging.info('Time delta: %s', diff)
