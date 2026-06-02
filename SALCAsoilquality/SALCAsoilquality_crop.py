# -*- coding: utf-8 -*-
"""
File name: SALCAsoilquality_crop.py
Created on Tue May 14 15:22:38 2019

Author: Agroscope, 'Life Cycle Assessment' Research Group, Switzerland
Date: 2026-06-02
Version: 1.0.0
Licence: GNU LGPLv3

Description: 
    This script assesses the impact of agricultural management practices on
    soil quality.

Calculation level:
    Crop

Related scripts: SALCAerosion_field.py, SALCAheavymetal_crop.py,
                 SALCAmapping_ppp.py, SALCAanimal_farm.py
    It uses input from these scripts.
"""

# %% import modules ===========================================================

import datetime as dt
import json as js
import re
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
logging.info('Start SALCAsoilquality crop')
logging.info(start)
logging.info('')

# create salca context
ctx = create_salca_context('crop')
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

# %% define classes ===========================================================
class Factors:
    kg2dt = 1/100  # convert kg to dt
    ha2m2 = 10000  # convert ha to m2
    density_slurry_kgpm3 = 1000  # slurry density [kg/m3]
    t2kg = 1000  # convert tonnes to kg

class Machine_combination:
    """
    Class representing a combination of machines based on the machine
    combination event. Automatically assigns several relevant characteristics
    for later calculations, as specified in the functions below.
    Keyword argument:
    event: Information from a machine combination event. Load with
        inp.get_events(). List of dictionaries containing the variables
        of the event as keys and their value as values.
    """

    def __init__(self, event):
        self.id = event['f_maco_id']
        self.vehicle = event['f_maco_main'][4:]
        self.front = event['f_maco_front'][4:]
        self.back = event['f_maco_back'][4:]
        self.load = 0

        self.weight_vehicle = (tab_vehicle['Gewicht [kg]']
                               [tab_vehicle['PythonName'] == self.vehicle
                                ]. values[0])
        self.weight_front = (tab_vehicle['Gewicht [kg]']
                             [tab_vehicle['PythonName'] == self.front
                              ]. values[0])
        self.weight_back = (tab_vehicle['Gewicht [kg]']
                            [tab_vehicle['PythonName'] == self.back
                             ]. values[0])
        self.type_front = (tab_vehicle['Maschinentyp']
                           [tab_vehicle['PythonName'] == self.front
                            ]. values[0])
        self.type_vehicle = (tab_vehicle['Maschinentyp']
                             [tab_vehicle['PythonName'] == self.vehicle
                              ]. values[0])
        self.type_back = (tab_vehicle['Maschinentyp']
                          [tab_vehicle['PythonName'] == self.back
                           ]. values[0])
        self.width_front = (tab_vehicle['Arbeitsbreite [m]']
                            [tab_vehicle['PythonName'] == self.front
                             ]. values[0])
        self.width_vehicle = (tab_vehicle['Arbeitsbreite [m]']
                              [tab_vehicle['PythonName'] == self.vehicle
                               ]. values[0])
        self.width_back = (tab_vehicle['Arbeitsbreite [m]']
                           [tab_vehicle['PythonName'] == self.back
                            ]. values[0])
        self.category_front = (tab_vehicle['Klassifikation']
                               [tab_vehicle['PythonName'] == self.front
                                ]. values[0])
        self.category_vehicle = (tab_vehicle['Klassifikation']
                                 [tab_vehicle['PythonName'] == self.vehicle
                                  ]. values[0])
        self.category_back = (tab_vehicle['Klassifikation']
                              [tab_vehicle['PythonName'] == self.back
                               ]. values[0])
        self.PS = (tab_vehicle['Leistung [PS]']
                   [tab_vehicle['PythonName'] == self.vehicle
                    ]. values[0])
        self.loadweight_vehicle = (tab_vehicle['Ladungs-gewicht [kg]']
                               [tab_vehicle['PythonName'] == self.vehicle
                                ]. values[0])
        self.loadweight_front = (tab_vehicle['Ladungs-gewicht [kg]']
                             [tab_vehicle['PythonName'] == self.front
                              ]. values[0])
        self.loadweight_back = (tab_vehicle['Ladungs-gewicht [kg]']
                            [tab_vehicle['PythonName'] == self.back
                             ]. values[0])
        self.totalweight_vehicle =  self.weight_vehicle +\
                                    self.loadweight_vehicle * 0.75
        self.totalweight_front   =  self.weight_front +\
                                    self.loadweight_front * 0.75
        self.totalweight_back    =  self.weight_back +\
                                    self.loadweight_back * 0.75
        self.load = (self.loadweight_vehicle
                       + self.loadweight_front
                       + self.loadweight_back
                       )*0.75
        self.totalweight = (self.weight_vehicle
                       + self.weight_front
                       + self.weight_back
                       + self.load
                       )

    def get_info(self):
        """
        Calculates characteristics of the machine combination relevant for
        soil compaction. The calculations account for two axles for the main
        vehicle with an optional additional axle on the front for a front-
        mounted machine and another optional axle on the back for a back-
        mounted machine. Two additional axles for trailers with two axles are
        currently not implemented.
        """
        def add_weight(Axle1, Axle2, code_v, factor, weight, v_type):
            """
            Adds input weight to Axle1 and Axle2, if the vehicle type
            v_type matches the vehicle code code_v of the weight distribution.
            Keyword arguments:
            Axle1: First axle to divide the added mass onto.
            Axle2: Second axle to divide the remaining part of the mass onto.
            code_v: Vehicle type for which the specified distribution of weight
                is designed. v_type needs to have the same vehichle type for
                the weight to be distributed onto the two axles.
            factor: Fraction of the weight added to Axle1. the remaining frac-
                tion of the weight is added to Axle2. (factor = 1 - "Lastkoeffizient")
            weight: The weight that needs to be distributed onto the two axles.
            v_type: Vehicle type of the machine, of which the weight is to be
                distributed.
            """
            if code_v == v_type:
                weight_axle = weight
                Axle1 += weight_axle*factor
                Axle2 += weight_axle*(1-factor)
            return Axle1, Axle2
        # weight distribution to the axles and calculation of tyre dimensions:
        Axle_front = 0
        Axle_1 = 0
        Axle_2 = 0
        Axle_back = 0
        # With the following definitions for tyre dimensions, only the axles
        # from the vehicle and from trailers are considered for soil compaction.
        # Additional axles from front or back machines are neglected (weight is
        # distributed over huge tyre dimensions to equal zero). Only the share
        # of the machine weights that are distributed onto the vehicle axles
        # are therefore relevant for soil compaction in the model.
        tyre_width_m = [9999, 9999, 9999, 9999]
        tyre_diam_m = [9999, 9999, 9999, 9999]
        if self.type_back == 'Anhänger':
            tyre_diam_m[3] = (0.1047*self.weight_back+303)/1000  # [m]
            tyre_width_m[3] = (0.0058*self.weight_back+175.83)/1000  # [m]
        if self.type_vehicle == 'Selbstfahrend':
            tyre_diam_m[1] = (1.9983*self.PS+1022.5)/1000
            tyre_diam_m[2] = (2.5216*self.PS+1333.2)/1000
            tyre_width_m[1] = (0.7261*self.PS+381.15)/1000
            tyre_width_m[2] = (0.8997*self.PS+434.55)/1000

        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Selbstfahrend', 0.4,
                                    self.totalweight_vehicle, self.type_vehicle)
        # Category for trailers of transporters (rear mounting is fully
        # distributed across the tractor vehicle. Corresponds to an additional
        # weight for the tractor vehicle)
        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Heckanbau Aufleger', 0.4,
                                    self.totalweight_back, self.type_back)
        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Frontanbau hängend', 1.2,
                                    self.totalweight_front, self.type_front)
        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Heckanbau klein', -0.5,
                                    self.totalweight_back, self.type_back)
        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Heckanbau mittel', -1,
                                    self.totalweight_back, self.type_back)
        Axle_1, Axle_2 = add_weight(Axle_1, Axle_2, 'Heckanbau gross', -1.5,
                                    self.totalweight_back, self.type_back)
        Axle_front, Axle_1 = add_weight(Axle_front, Axle_1,
                                        'Frontanbau Stützrad', 0.5,
                                        self.totalweight_front, self.type_front)
        Axle_2, Axle_back = add_weight(Axle_2, Axle_back, 'Heckanbau Stützrad',
                                       0.5, self.totalweight_back, self.type_back)
        Axle_2, Axle_back = add_weight(Axle_2, Axle_back, 'Anhänger', 0.5,
                                       self.totalweight_back, self.type_back)

        Axle_weights = np.array([Axle_front, Axle_1, Axle_2, Axle_back])
        Axle_distribution = list(Axle_weights / self.totalweight)
        Axle_weights = list(Axle_weights)
        swath_m = max([self.width_front, self.width_vehicle, self.width_back])
        return Axle_weights, Axle_distribution, tyre_diam_m, tyre_width_m, swath_m

# %% define functions =========================================================
def read_table(path):
    """Read csv tables"""
    tab = pd.read_csv(path,
                      sep=';',
                      header=6,
                      encoding='utf-8-sig')
    return tab


def read_pars(path):
    """Read CSV file"""
    tab = pd.read_csv(path,
                      sep=';',
                      header=0,
                      encoding='utf-8-sig')
    tab = tab.set_index('NameEN')
    return tab


def from_table(tab, col, col2, name):
    """
    Derive a value from a table.

    Keyword arguments:
    tab: Table to extract values from.
    col: Column in the table to extract values from.
    col2: Column in the table with the condition of the row.
    name: Match in col2 to derive the row of the extracted value.
    """
    try:
        value = tab[col][tab[col2] == name].values[0]
    except ValueError as exc:
        raise ValueError(f"Value could not be found in the table for "
                         f"'{name}' in column '{col}'") from exc
    return value


def derive_month(dates):
    months = []
    for date_str in dates:
        date = dt.datetime.strptime(date_str, '%Y-%m-%d')
        months.append(date.month)
    return months


def derive_soil_state(application_types, c_eros_permaculture, looseness_after,
                      first_tr_soil_date):
    """
    derive soil state: 
    for every treatment we need to know what the soil looseness at the time
    of the treatment is. The soil treatments and sowing events are applied on 
    certain soil looseness which is defined in the machinery table. This is
    extracted as the looseness_before. Soil treatments and sowing events also
    determine what the soil looseness is for the later treatments, depending 
    on the soil looseness after the soil treatments and after sowing as well
    as the time passed since the last sowing event.
    """

    soil_states = []
    last_appl_date = dt.datetime(1000, 1, 1, 0, 0)

    # for multiple treatments in one harvest or harvest_sepr event, the
    # dates must be appended in order to derive a soil state for the additional
    # treatments as well [date_ff]:
    if 'date_ff' in application_types.keys():
        for date_ff in application_types['date_ff']:
            application_types['date_dt'].append(dt.datetime.strptime(date_ff, '%Y-%m-%d'))

    if c_eros_permaculture == 1:
        if 'looseness_before' in application_types:
            soil_states.extend(application_types['looseness_before'])
            w.warn("Soil_treatment/sowing on permanent crop. Soil "+\
                  "looseness = 'solid' has been set for all treatments. "+\
                  "Please check if this is valid.")
            stderr.flush()  # show warning immediately
        else:
            soil_states.extend(['fest'] * len(application_types['date_dt']))
        logging.debug("tr_on_permaculture: soil_states = %s", soil_states)
    else:
        # only soil treatments and sowing events have looseness_before as a key
        # in the dict and need to be treated different than other treatments.
        if 'looseness_before' in application_types:
            for index, looseness in enumerate(application_types['looseness_before']):
                # soil looseness at the current treatment:
                soil_states.append(looseness)
                # determine the soil looseness after the last soil treatment
                # or sowing event:
                if application_types['date_dt'][index] == max(application_types['date_dt']):
                    last_appl_date = application_types['date_dt'][index]
                    last_appl_looseness = application_types['looseness_after'][index]

            if last_appl_date > looseness_after['date_dt']:
                looseness_after['date_dt'] = last_appl_date
                looseness_after['looseness'] = last_appl_looseness
            logging.debug("tr_soil&sowing: soil_states = %s", soil_states)
        else:
            for index, tr_date in enumerate(application_types['date_dt']):
                # soil_states definition for treatments before soil tr. and sowing
                if tr_date <= first_tr_soil_date or \
                    first_tr_soil_date == dt.datetime(1000, 1, 1, 0, 0):
                    soil_states.append('fest')
                else:
                    # soil_states definition for treatments after soil tr. and sowing
                    if tr_date - looseness_after['date_dt'] >= dt.timedelta(days=28)\
                        and looseness_after['looseness'] == 'locker':
                        # loose soil will settle after some time (defined as 1 month)
                        soil_states.append('abgesetzt')
                    else:
                        # treatments (e.g. fert/manure) between soil tr. and
                        # sowing have the same soil_state like after sowing,
                        # because once the soil is loose, it stays for a while.
                        soil_states.append(looseness_after['looseness'])
            logging.debug("tr_after_sowing: soil_states = %s", soil_states)

    return soil_states, looseness_after


def Treatment_evaluation(month, weight_kg,
                         axle_load_distr, tyre_diam_m,
                         tyre_width_m, swath_m, soil_state,
                         fi_soil_depth_cm, fi_soil_type, f_climate_type):
    """
    Evaluation of a single treatment run on one crop on the risk of
    soil compaction.

    Keyword arguments:
    month: month of the treatment as integer (Januar: 1,
                                              Februar: 2,
                                              ...,
                                              Dezember: 12)
    weight_kg: Weight [kg] of the machine combination. This includes the main vehicle, 
        optional front and back elements as well as the load (additional weight). 
        For the additional weight that changes during the treatment (e.g. application of 
        a substance), 75% of the maximum load is used for the calculation.
    axle_load_distr: np.array containing the fractions [%/100] of load distributed 
        on all axles. Needs to sum to 100%.
    tyre_diam_m: np.array with tyre diameters [m] for all axles.
    tyre_width_m: np.array with tyre width [m] for all axles.
    swath_m: treatment swath [m]
    soil_state: Soil state. Allowed values are 'fest', 'abgesetzt' and 'locker'.
    fi_soil_depth_cm: Depth [m] of soil treatment. Standard: 0.35 m, common plough: 0.1 m.

    Output:
    evaluation: Evaluation of a single treatment on a single crop.
    mp_worked_area_frac: ideal fraction [%/100] of the area with direct contact to the tyres
    soil_pressure_max_kPa: maximum pressure on an axle [kPa]
    
    """

    # check climate type to load the matching table
    if f_climate_type == '001 dry':
        tab_somo = tab_somo_dry
    elif f_climate_type == '002 humid':
        tab_somo = tab_somo_humid
    elif f_climate_type == '003 wet':
        tab_somo = tab_somo_wet

    # setup
    tyre_width_m = np.array(tyre_width_m)
    tyre_diam_m = np.array(tyre_diam_m)
    axle_load_distr = np.array(axle_load_distr)

    # Calculate contact area [m^2] from tyre width [m]
    # and tyre diameter [m]
    axle_contact_area_m2 = np.multiply(tyre_width_m, tyre_diam_m)*2.*0.27

    # Calculate contact pressure [kPa] from load on the axles [kg],
    # gravity [m/s^2] / contact area [m^2].
    # Division by 1000 for converting Pa -> kPa
    axle_load_kg = np.multiply(
        weight_kg, (np.array(axle_load_distr)))
    contact_pressure_kPa = np.divide(
        (axle_load_kg*9.81), (axle_contact_area_m2*1000.))

    # Calculate angle of the pressure in the soil [rad]
    pressure_angle_rad = np.arctan((np.divide(tyre_width_m,2.0))/(fi_soil_depth_cm/100))

    # Derive factor for soil moisture
    pattern = r'[0-9]'
    fi_soil_type_strip=re.sub(pattern,"",fi_soil_type).strip()
    somo_index = tab_somo[fi_soil_type_strip][tab_somo['month'] == month].values[
        0]
    soil_cf = tab_m_cf[soil_state][tab_m_cf['soil moisture'] == somo_index]

    # Calculate pressure [kPa] applied to the soil per axle.
    soil_pressure_kPa = np.multiply(contact_pressure_kPa,
                                    (1 - np.cos(pressure_angle_rad)
                                     ** soil_cf.values[0])
                                    )
    logging.debug("maximal calculated pressure applied to soil per axle %s",
                  soil_pressure_kPa)

    # derive the pressure of the relevant axle (maximal pressure).
    soil_pressure_max_kPa = np.amax(soil_pressure_kPa)

    # Index of the relevant axle
    soil_pressure_max_id = np.where(soil_pressure_kPa
                                    == soil_pressure_max_kPa)
    # derive relevant tyre width [m]
    mp_tyre_width_m = np.amax(tyre_width_m[soil_pressure_max_id])

    # Calculate the fraction of area, on which the relevant pressure was applied
    # -> fraction of worked area [%/100]
    mp_worked_area_frac = mp_tyre_width_m*2.0 / swath_m

    # Derive the evaluation of the treatment from table.

    soil_pressure_classes=np.array(tab_treatment.iloc[0][1:tab_treatment.shape[1]]).astype(int)
    # soil_pressure_classes = np.array([150, 120, 90, 60, 30, 0])

    soil_pressure_code = np.amax(soil_pressure_classes[
        soil_pressure_classes <= soil_pressure_max_kPa])
    # m_worked_area_frac_classes = np.array([50, 25, 10, 0])  # categories
    m_worked_area_frac_classes= np.array(tab_treatment['share line area'][
        1:tab_treatment.shape[0]]).astype(int)

    m_worked_area_frac_code = np.amax(m_worked_area_frac_classes
                                      [m_worked_area_frac_classes
                                       <= mp_worked_area_frac*100.0])
    tr_evaluation = tab_treatment[str(soil_pressure_code)][
        tab_treatment['share line area'] == m_worked_area_frac_code]
    tr_evaluation = tr_evaluation.values[0]

    # return results of one treatment
    return [tr_evaluation, mp_worked_area_frac, soil_pressure_max_kPa]


def grazing_evaluation_prep(*, past_d, past_h, head, area, anim_type, 
                            dwd = None, sl = None, claw = None, mass = None,
                            soil_firm = "firm", soil_moist = "moist"):
    """
    Preparation for evaluation of soil compaction risk from grazing

    Parameters
    ----------
    past_d : float
        grazing period [days]
    past_h : float
        daily grazing hours [hours]
    head : int
        number of animals (can be livestock units if the default characteristics are used)
    area : float
        pasture area [ha]
    anim_type : str
        animal category
    dwd : float, optional
        mean daily walking distance [km]
    sl : float, optional
        mean stride length [cm]
    claw : float, optional
        hoof or claw contact area [cm2]
    mass : float, optional
        mass of animal [kg]
    soil_firm : str, optional
        soil firmness category ("loose", "semi-firm", "firm")
    soil_moist : str, optional
        soil moisture category ("dry", "moist", "wet")
    
    Returns
    -------
    float
        Percentage of trampled area [%]
    float
        Soil pressure under the claws [kPa]
    """
    # no calculation without these inputs but warning
    if None in [past_d, past_h, head, area, anim_type]:
        w.warn("The data are insufficient to evaluate soil compaction risk from grazing.")
        stderr.flush()  # show warning immediately
        return [np.nan, np.nan]
    
    # set default values if input not provided and warn user:
    # Animal categories other than dairy cattle can be approximated by LU numbers 
    # as data input while using the default characteristics from dairy cattle.
    if None in [dwd, sl, claw, mass]:
        w.warn("Some livestock characteristics were set to default"
               "values for the evaluation of soil compaction risk from grazing.")
        stderr.flush()  # show warning immediately
        if anim_type != "livestock_cattle_dairy":
            w.warn("The default values represent dairy cattle, but the assessed "
                  "livestock category is %s. This proxy can be valid if livestock types are similar"
                  " and/or if livestock units instead of number of animals are provided." % (anim_type))
            stderr.flush()  # show warning immediately
    if dwd is None:
        dwd = 8
    if sl is None:
        sl = 81
    if claw is None:
        claw = 90
    if mass is None:
        mass = 650

    # convert units
    area = area * 10000  # ha to m2
    dwd = dwd * 1000  # km to m
    sl = sl / 100  # cm to m
    claw = claw / 10000  # cm2 to m2

    # look up concentration factor
    conc_fact_tab = pd.DataFrame([[4, 2, 2], [5, 3, 2], [6, 4, 3]],
                                 index = ["dry", "moist", "wet"],
                                 columns = ["loose", "semi-firm", "firm"])
    conc_fact = conc_fact_tab.loc[soil_moist, soil_firm]

    # estimate alpha
    alpha = np.arctan(
        np.sqrt(claw / 3.14) / # half width of hoof or claw [m] as circle radius
        0.1)  # reference soil depth [m]

    # calculate percentage of trampled area [%]
    trampled_area = head * 2 * dwd/sl * claw/area * \
        past_d/365 * past_h/24 * 100

    # calculate soil pressure under the claws [kPa], 1 Pa = 1 kg m-1 s-2
    soil_pressure = (mass * 9.81 /  # gravitational constant [m s-2]
        (2 * claw)) * (1 - np.cos(alpha)**conc_fact) / 1000

    return [trampled_area, soil_pressure]


def compaction_evaluation(area_perc, soil_pressure):
    """
    Classification of compaction impact based on look-up table
    
    This function can be used for wheeling and grazing.

    Parameters
    ----------
    area_perc : float
        Percentage of wheeled or trampled area [%]
    soil_pressure_kPa : float
        Soil pressure under the tyre or claws [kPa]
    
    Returns
    -------
    int
        Evaluation (0, -1, or -2)
    """
    if all(~np.isnan([area_perc, soil_pressure])):
        evaluation = tab_treatment.iloc[
            np.min(np.where(tab_treatment.iloc[:,0] <= area_perc)),
            np.min(np.where(tab_treatment.columns[1:].astype(int) <= soil_pressure))+1]
        evaluation = int(evaluation)
    else:
        evaluation = np.nan

    return evaluation


# %% input for preparation part ===============================================

logging.info("Start time for preparation part %s", dt.datetime.now(tz=None))

# %%% Farm

f_climate_type = inp.f_climate_type  # Climate type (arid, humid, wet)
f_climate_zone = inp.f_climate_zone[4:]  # Climate zone (A - G)
f_salcaprep = js.loads(inp.f_salcaprep)

# %%% Field
fi_soil_type = inp.fi_soil_type  # soil type (sand, loam, silt, clay)
fi_soil_kgpm3 = inp.fi_soil_kgpm3  # soil density [kg/m3]
fi_clay_frac = inp.fi_clay_frac  # clay content of the soil [0,1], from SALCAprep_field
fi_humus_perc = inp.fi_humus_perc  # humus content of the soil [%]
fi_pH = inp.fi_pH  # pH of the soil
fi_soil_depth_cm = inp.fi_soil_depth_cm  # soil depth [cm]
fi_eros_mm = inp.fi_eros_mm  # erosion on the field in mm, from SALCAerosion

# %%% Crop and Treatments
# derive crop type from context (string, Python code of the crop)
crop = ctx.crop.crop_definition_name

c_ca_ha = inp.c_ca_ha  # crop area (cropland or pasture) [ha]

# grazing takes place at the crop level
in_past_no_days = [value['c_past_d']
                   for value in inp.get_events('c_grazing')]  # days
in_past_no_LSU = [value['c_past_LU']
                  for value in inp.get_events('c_grazing')]  # livestock units
in_past_type = [value['c_past_LU_type']
                  for value in inp.get_events('c_grazing')]  # livestock type
in_past_h = []
for val in in_past_type:
    try:
        in_past_h.append(f_salcaprep['f_past_h'][val])
    except KeyError as e:
        in_past_h.append(4)
        w.warn((f"KeyError with key {e}\n"
                f"Animal category {val} does not exist on the farm. "
                f"A standard grazing duration of 4 hours is assumed for the foreign animal category."))
        stderr.flush()  # show warning immediately

# heavy metal inputs into the soil on crop level, from SALCAheavymetal [mg/a]
soil_Cu_mgpa = inp.c_e_soil_cu_mg
soil_Cd_mgpa = inp.c_e_soil_cd_mg
soil_Zn_mgpa = inp.c_e_soil_zn_mg
soil_Pb_mgpa = inp.c_e_soil_pb_mg
soil_Ni_mgpa = inp.c_e_soil_ni_mg
soil_Cr_mgpa = inp.c_e_soil_cr_mg
soil_Hg_mgpa = inp.c_e_soil_hg_mg

# organic pollutant inputs
soil_PCDD_PCDF = np.nan  # required input data not available
soil_PAH = np.nan  # required input data not available
soil_PCB = np.nan  # required input data not available

# derive information from SALCAprep_crop
c_salcaprep_str = inp.c_salcaprep
c_salcaprep = js.loads(c_salcaprep_str)
c_protective_sowi = c_salcaprep['c_protective_sowi']
c_eros_permaculture = c_salcaprep['c_eros_permaculture']  # for soil looseness
harv_event = c_salcaprep['tr_harv']  # harvest
harv_sepr_event = c_salcaprep['tr_harv_sepr']  # harvest secondary product (e.g. straw)
sowi_event = c_salcaprep['tr_sowi']  # sowing
maint_event = c_salcaprep['tr_maint']  # maintenance events
ppp_event = c_salcaprep['tr_ppp']  # plant protection products
fertilisation_event = c_salcaprep['tr_fert']  # mineral fertilisation
manure_l_event = c_salcaprep['tr_manure_l']  # liquid manure
manure_s_event = c_salcaprep['tr_manure_s']  # solid manure
soil_trea_event = c_salcaprep['tr_soil']  # soil treatment
mc_dict = inp.get_events('treatment_maco_event')  # machine combinations

# %% prep output ==============================================================

prep_sq = {
    'f_climate_type': f_climate_type,
    'f_climate_zone': f_climate_zone,
    'crop': crop,
    'harv_event': harv_event,
    'harv_sepr_event': harv_sepr_event,
    'sowi_event': sowi_event,
    'maint_event': maint_event,
    'ppp_event': ppp_event,
    'fertilisation_event': fertilisation_event,
    'manure_l_event': manure_l_event,
    'manure_s_event': manure_s_event,
    'soil_trea_event': soil_trea_event,
    'fi_eros_mm': fi_eros_mm,  # [mm], from SALCAerosion
    'c_ca_ha': c_ca_ha,
    'fi_soil_type': fi_soil_type,
    'fi_soil_kgpm3': fi_soil_kgpm3,
    'fi_clay_frac': fi_clay_frac,  # [%]
    'fi_humus_perc': fi_humus_perc,
    'fi_pH': fi_pH,
    'in_past_no_days': in_past_no_days,
    'in_past_no_LSU': in_past_no_LSU,
    'soil_Cd_mgpa': soil_Cd_mgpa,  # from SALCAheavymetal crop
    'soil_Cu_mgpa': soil_Cu_mgpa,
    'soil_Zn_mgpa': soil_Zn_mgpa,
    'soil_Pb_mgpa': soil_Pb_mgpa,
    'soil_Ni_mgpa': soil_Ni_mgpa,
    'soil_Cr_mgpa': soil_Cr_mgpa,
    'soil_Hg_mgpa': soil_Hg_mgpa,
    'fi_soil_depth_cm': fi_soil_depth_cm,
    'mc_dict': mc_dict,
    'c_protective_sowi': c_protective_sowi,
    'c_eros_permaculture': c_eros_permaculture
}
logging.info("End time of preparation part %s", dt.datetime.now(tz=None))

# %% Calculation part of the module ===========================================

# %%% load reference tables
logging.info("Start time of calculation part %s",dt.datetime.now(tz=None))
# load crop table
tab_crops = pd.DataFrame(data=js.loads(inp.tab_crops)['data'],
                         columns=js.loads(inp.tab_crops)['columns'],
                         index=js.loads(inp.tab_crops)['index'])
# load fertiliser table
tab_manu = pd.DataFrame(data=js.loads(inp.tab_manu)['data'],
                        columns=js.loads(inp.tab_manu)['columns'],
                        index=js.loads(inp.tab_manu)['index'])
# load machine table
tab_vehicle = pd.DataFrame(data=js.loads(inp.tab_mach)['data'],
                           columns=js.loads(inp.tab_mach)['columns'],
                           index=js.loads(inp.tab_mach)['index'])

# load soil moisture tables
tab_somo_dry = read_table('SQ_tables_somo_dry.csv')
tab_somo_humid = read_table('SQ_tables_somo_humid.csv')
tab_somo_wet = read_table('SQ_tables_somo_wet.csv')
# load table concentration factor
tab_m_cf = read_table('SQ_tables_m_cf.csv')
tab_m_cf = tab_m_cf.drop(tab_m_cf.columns[0], axis=1)
# load table evaluation of treatments
tab_treatment = read_table('SQ_tables_treatment.csv')
tab_treatment = tab_treatment.drop(tab_treatment.columns[0], axis=1)
# load earthworm table
tab_earthworm = read_table('SQ_tables_earthworm.csv')
tab_earthworm = tab_earthworm.drop(tab_earthworm.columns[0:4], axis=1)
# load table soil state
tab_soil_state = read_table('SQ_tables_soil_state.csv')
# load table soil quality parameters
tab_pars = read_pars('SALCAsoilquality_pars.csv')

# %%% Farm input data
# climate type
f_climate_type = prep_sq['f_climate_type']
# climate zone
f_climate_zone = prep_sq['f_climate_zone']
# organic substance (OS) content in farm manure (computed in SALCAanimal)
f_sman_kgOSpt = inp.f_sman_kgOSpt
f_lman_kgOSpm3 = inp.f_lman_kgOSpm3

# %%% Treatment input data
crop = prep_sq['crop']  # crop type
# convert the date from string to date.datetime
key_list = ['soil_trea_event', 'sowi_event', 'fertilisation_event',
            'manure_l_event', 'manure_s_event', 'ppp_event', 'maint_event',
            'harv_event', 'harv_sepr_event']
for key in prep_sq:
    if key in key_list:
        for i, date in enumerate(prep_sq[key]['date_dt']):
            prep_sq[key]['date_dt'][i] = dt.datetime.strptime(
                                            prep_sq[key]['date_dt'][i], '%Y-%m-%d')
soil_treatment = prep_sq['soil_trea_event']
sowing = prep_sq['sowi_event']
fertilisation = prep_sq['fertilisation_event']
manure_l = prep_sq['manure_l_event']
manure_s = prep_sq['manure_s_event']
ppp = prep_sq['ppp_event']
maint = prep_sq['maint_event']
harvest = prep_sq['harv_event']
harvest_sepr = prep_sq['harv_sepr_event']
mc_dict = prep_sq['mc_dict']  # dictionary of the machine combination event

# %%% Field input data
fi_soil_type = prep_sq['fi_soil_type']  # soil type
fi_soil_kgpm3 = prep_sq['fi_soil_kgpm3']  # soil density [kg/m3]
fi_clay_frac = prep_sq['fi_clay_frac']  # clay content [0,1]
fi_humus_perc = prep_sq['fi_humus_perc']  # humus content [%/100]
fi_pH = prep_sq['fi_pH']  # pH []
fi_soil_depth_cm = prep_sq['fi_soil_depth_cm']  # soil depth [cm]
fi_eros_mm = prep_sq['fi_eros_mm']  # erosion from SALCAerosion

# %%% Crop input data
# protective sowing applies for crop?
c_protective_sowi = prep_sq['c_protective_sowi']
# is the crop a permanent crop or older grassland ley?
c_eros_permaculture = prep_sq['c_eros_permaculture']
# derive if the crop is grassland or arable land
is_grass = c_eros_permaculture
is_arable = 1-c_eros_permaculture
c_ca_ha = prep_sq['c_ca_ha']  # crop area [ha]
# list of number of days grazing [days]
in_past_no_days = prep_sq['in_past_no_days']
# list of livestock units grazing [LSU]
in_past_no_LSU = prep_sq['in_past_no_LSU']
# heavy metals [mg/a]
soil_Cd_mgpa = prep_sq['soil_Cd_mgpa']
soil_Cu_mgpa = prep_sq['soil_Cu_mgpa']
soil_Zn_mgpa = prep_sq['soil_Zn_mgpa']
soil_Pb_mgpa = prep_sq['soil_Pb_mgpa']
soil_Ni_mgpa = prep_sq['soil_Ni_mgpa']
soil_Cr_mgpa = prep_sq['soil_Cr_mgpa']
soil_Hg_mgpa = prep_sq['soil_Hg_mgpa']

# %% Initiate print ===========================================================

logging.info('Output SALCAsoilquality crop')
logging.info('for farm %s with ID %d', ctx.farm.farm_name, ctx.farm.farm_id)
logging.info('for field %s with ID %d', ctx.field[1], ctx.field_id)
logging.info('for crop %s with ID %d with name %s', ctx.crop[2], ctx.crop_id,
             ctx.crop[1])
if ctx.livestock is not None:
    logging.info('for livestock %s with ID %d with name %s', ctx.livestock[2],
                 ctx.livestock_id, ctx.livestock[1])
logging.info('')

# %% Calculations - preparations ==============================================

calc_prep = dt.datetime.now(tz=None)
logging.info("Calc preparations %s", calc_prep)
# fraction of harvest residues
# hres_frac is the fraction of kg harvest from events with harvest
# residues to the total harvest amount.

# If an event for harvest of the secondary product (e.g. straw) is present
# (= has a date), there are no optional harvest residues, else there are.
if harvest_sepr['date'] == []:
    hres_frac = 1
else:
    hres_frac = 0

# derive if the applied lime [kg] exceeds 10 dt/ha
lime_10dt = 0
lime_kg = 0
for i, fert in enumerate(fertilisation['variable']):
    if fert in ['Ca Kalk', 'Ca Karbonationskalk', 'Ca Meeresalgenkalk']:
        lime_kg += fertilisation.lime_kg[i]
if lime_kg*Factors.kg2dt/c_ca_ha > 10:
    lime_10dt = 1

# Average humus accumulation from solid and liquid farm manure (from tab_manu)
f_sman_huac_kgCpt = from_table(tab_manu, 'SQ: SALCA Humusacc kgCpUnit',
                                       'NameEN', '008 Mist unspezifiziert')
f_lman_huac_kgCpm3 = from_table(tab_manu, 'SQ: SALCA Humusacc kgCpUnit',
                                       'NameEN', '008 Guelle unspezifiziert')

n_manure_s = len(manure_s['amount_t'])  # number of solid manure applications
n_manure_l = len(manure_l['amount_m3'])  # number of slurry applications
n_ppp = len(ppp['date'])  # number of ppp applications

# Treatment lists
treatment_maco_list = []  # machine combination [number]
treatment_maco_list.extend(soil_treatment['MC'])
treatment_maco_list.extend(sowing['MC'])
treatment_maco_list.extend(fertilisation['MC'])
treatment_maco_list.extend(manure_l['MC'])
treatment_maco_list.extend(manure_s['MC'])
treatment_maco_list.extend(ppp['MC'])
treatment_maco_list.extend(maint['MC'])
treatment_maco_list.extend(harvest['MC'])
treatment_maco_list.extend(harvest['MC_ff'])
treatment_maco_list.extend(harvest_sepr['MC'])
treatment_maco_list.extend(harvest_sepr['MC_ff'])
tr_month = []  # month of treatment [month]
tr_month.extend(derive_month(soil_treatment['date']))
tr_month.extend(derive_month(sowing['date']))
tr_month.extend(derive_month(fertilisation['date']))
tr_month.extend(derive_month(manure_l['date']))
tr_month.extend(derive_month(manure_s['date']))
tr_month.extend(derive_month(ppp['date']))
tr_month.extend(derive_month(maint['date']))
tr_month.extend(derive_month(harvest['date']))
tr_month.extend(derive_month(harvest['date_ff']))
tr_month.extend(derive_month(harvest_sepr['date']))
tr_month.extend(derive_month(harvest_sepr['date_ff']))

tr_soil_state = []  # treatment soil state
looseness_init = {'date_dt':dt.datetime(1000, 1, 1, 0, 0),'looseness':[]}
# first soil treatment date
if soil_treatment['date_dt'] == []:
    first_tr_soil_date = dt.datetime(1000, 1, 1, 0, 0)
else:
    first_tr_soil_date = min(soil_treatment['date_dt'])

logging.debug('soil state during soil treatment')
soil_state_tr_soil, looseness_throughout =\
    derive_soil_state(soil_treatment, c_eros_permaculture,
                      looseness_init.copy(), first_tr_soil_date)
tr_soil_state.extend(soil_state_tr_soil)

logging.debug('soil state during sowing')
soil_state_sowi, looseness_throughout =\
    derive_soil_state(sowing, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_sowi)

logging.debug('soil state during fertilisation')
soil_state_fert, looseness_throughout =\
    derive_soil_state(fertilisation, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_fert)

logging.debug('soil state during slurry spreading')
soil_state_manure_l, looseness_throughout =\
    derive_soil_state(manure_l, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_manure_l)

logging.debug('soil state during solid manure spreading')
soil_state_manure_s, looseness_throughout =\
    derive_soil_state(manure_s, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_manure_s)

logging.debug('soil state during pesticide application')
soil_state_ppp, looseness_throughout =\
    derive_soil_state(ppp, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_ppp)

logging.debug('soil state during maintenance treatment')
soil_state_maint, looseness_throughout =\
    derive_soil_state(maint, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_maint)  # soil state during maintenance treatment

logging.debug('soil state during harvest')
soil_state_harvest, looseness_throughout =\
    derive_soil_state(harvest, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_harvest)

logging.debug('soil state during harvest of secondary product')
soil_state_harvest_sepr, looseness_throughout =\
    derive_soil_state(harvest_sepr, c_eros_permaculture, looseness_throughout,
                      first_tr_soil_date)
tr_soil_state.extend(soil_state_harvest_sepr)

tr_weight_kg = []
tr_axle_load_distr = []
tr_tyre_diam_m = []
tr_tyre_width_m = []
tr_swath_m = []

# get machine combinations defined on farm level
mc_id = []
for machine_combination in mc_dict:
    mc_id.append(str(machine_combination['f_maco_id']))

logging.debug("treatment_maco_list")
logging.debug(treatment_maco_list)
# iterate over the treatments and calculate for the used machine combinations
# the parameters needed to evaluate soil compaction
for i, mc in enumerate(treatment_maco_list):
    if mc in mc_id:
        logging.debug("i=%d; mc=%s", i, mc)
        mc_index = mc_id.index(mc)
        logging.debug("mc_index=%s", mc_index)
        MashC = Machine_combination(mc_dict[mc_index])
        tr_weight_kg.append(MashC.totalweight)
        Axle_weights, Axle_distribution, tyre_diam_m, tyre_width_m, swath_m = MashC.get_info()
        tr_axle_load_distr.append(Axle_distribution)
        tr_tyre_diam_m.append(tyre_diam_m)
        tr_tyre_width_m.append(tyre_width_m)
        tr_swath_m.append(swath_m)
        logging.debug("i2=%d; mc=%s\n\n", i, mc)
    else:
        w.warn((f"A machine combination couldn't be found for one of the treatments."
                f"\nmaco in list: {mc}, treatment number: {i}\n"))
        stderr.flush()  # show warning immediately
        tr_weight_kg.append(0)
        tr_axle_load_distr.append([0])
        tr_tyre_diam_m.append([0])
        tr_tyre_width_m.append([0])
        tr_swath_m.append(0)

# %% Calculations - Impact assessment =========================================

# dict to collect the Impact assessment results
sq_crop = {}

# %% Impact assessment - Soil texture stabilisation ===========================

cultural_value = from_table(tab_crops, 'SQ Cultural Value', 'NameEN', crop)

# cultural value adding to the crop rotation value of grassland and arable crops
crop_rotation_grass = cultural_value * is_grass
crop_rotation_arable = cultural_value * is_arable

logging.debug('Soil texture stabilisation:')
logging.debug('Crop rotation value grassland: %s', crop_rotation_grass)
logging.debug('Crop rotation value arable crops: %s', crop_rotation_arable)
logging.debug('')

sq_crop['c_crop_rotation_grass'] = crop_rotation_grass
sq_crop['c_crop_rotation_arable'] = crop_rotation_arable

# %% Impact assessment - Soil texture formation ===============================

soil_texture_hres_frac = 0

if from_table(tab_crops, 'SQ Crop Residues soil texture formation', 'NameEN', crop) == 1:
    # note the fraction of harvest residues []
    soil_texture_hres_frac = hres_frac

logging.debug('Soil texture formation:')
logging.debug('Fraction of harvest residue affecting soil texture formation: %i',
              soil_texture_hres_frac)
logging.debug('')

sq_crop['c_soil_texture_hres_frac'] = soil_texture_hres_frac

# %% Impact assessment - Humus balance ========================================

impact_assessment_hb = dt.datetime.now(tz=None)
logging.info("Impact Assessment humus balance %s", impact_assessment_hb)

is_root_crop = from_table(tab_crops, 'SQ Root Crop', 'NameEN', crop)

# green manure or wildflower fallow (1) or not
is_gr_manure_wf_fallow = from_table(
    tab_crops, 'SQ Green Manure / Wildflower Fallow', 'NameEN', crop)

# Prefered minimal humus content []
m_humus_min = 0.53+(0.065*fi_clay_frac*100)
# mineralisation coefficient (gross)
mineralisation_gross = 1.6-(0.012*fi_clay_frac*100)
# pH correction
if fi_pH > 7:
    mineralisation_pH = -0.2*(fi_pH-7)
else:
    mineralisation_pH = 0

# soil treatment correction
mineralisation_soil = min(0.2, is_root_crop*0.5)
# correction for green manure and seed pasture
mineralisation_gr_manure_wf_fallow = max(-0.2, -is_gr_manure_wf_fallow*0.5)

# mineralisation coefficient (net)
mineralisation_net = (mineralisation_gross
                      + mineralisation_pH
                      + mineralisation_soil
                      + mineralisation_gr_manure_wf_fallow
                      )

# humus loss (kg/ha)
# Here we apply the bulk density ("Lagerungsdichte") corrected by the clay content
# for computing the mass of 1 ha (=100m*100m) soil with depth = 0.3 m
humus_loss_kgpha = -fi_soil_kgpm3*0.3*100*100*(m_humus_min/100)*(mineralisation_net/100)

# humus formation from belowground residues [kg/ha]
m_humus_from_residues_kgpha = from_table(tab_crops,
                                         'SQ Below ground and mandatory above ground crop residues',
                                         'NameEN',
                                         crop
                                         )
if np.isnan(m_humus_from_residues_kgpha):
    logging.debug('Humus balance: not assessed for this crop:')
    logging.debug(crop)
    logging.debug('')

    sq_crop['c_humus_balance_net_kg'] = float("nan")
    sq_crop['c_humus_balance_gross_kgpha'] = float("nan")
    sq_crop['c_humus_balance_area_ha'] = float("nan")
else:
    # humus formation from manure application [kg/ha]
    m_humus_from_fert_kg = []
    for i in range(n_manure_s):
        if manure_s['variable'][i] == 'solid_farm_manure':
            # farm manure:
            # humus accumulation in kgCpt calculated in SALCAanimal
            m_humus_from_fert_kg.append(f_sman_huac_kgCpt * manure_s['amount_t'][i])
        else:
            # imported organic manure:
            # humus accumulation in kgCpt coming from SALCAtables_manu
            m_humus_from_fert_kg.append(from_table(tab_manu,
                                                   'SQ: SALCA Humusacc kgCpUnit',
                                                   'NameEN',
                                                   manure_s['variable'][i]
                                                   ) * manure_s['amount_t'][i])
    for i in range(n_manure_l):
        if manure_l['variable'][i] == 'liquid_farm_manure':
            # farm manure:
            # humus accumulation in kgCpm3 calculated in SALCAanimal
            m_humus_from_fert_kg.append(f_lman_huac_kgCpm3 * manure_l['amount_m3'][i])
        else:
            # imported organic manure:
            # humus accumulation in kgCpm3 coming from SALCAtables_manu
            m_humus_from_fert_kg.append(from_table(tab_manu,
                                                   'SQ: SALCA Humusacc kgCpUnit',
                                                   'NameEN',
                                                   manure_l['variable'][i]
                                                   ) * manure_l['amount_m3'][i])

    m_humus_from_fert_kgpha = np.nansum(m_humus_from_fert_kg)/c_ca_ha
    # Humus formation from aboveground harvest residues [kg/ha]
    # (intermediate crops are assessed as separate crops just like normal crops)
    m_humus_neubildung_oberfl_kgpha = np.nansum(float(from_table(tab_crops,
                                                 'SQ Optional Above Ground Crop Residues',
                                                 'NameEN',
                                                 crop
                                                 ))) * hres_frac

    # Gross humus balance (kg/ha)
    humus_balance_gross_kgpha = (humus_loss_kgpha
                                 + m_humus_from_residues_kgpha
                                 + m_humus_from_fert_kgpha
                                 + m_humus_neubildung_oberfl_kgpha)
    # Net humus balance (kg)
    humus_balance_net_kg = humus_balance_gross_kgpha * c_ca_ha

    logging.debug('Humus balance:')
    logging.debug('per area: % .2f kg/ha: ', humus_balance_gross_kgpha)
    logging.debug('net: % i kg: ', humus_balance_net_kg)
    logging.debug('')

    sq_crop['c_humus_balance_net_kg'] = humus_balance_net_kg
    sq_crop['c_humus_balance_gross_kgpha'] = humus_balance_gross_kgpha
    sq_crop['c_humus_balance_area_ha'] = c_ca_ha

# %% Earthworm protection =====================================================

# Protective sowing is evaluated in SALCAprep_crop

# cutting level of grassland


worm_protection_cutting_level = 0
for i in np.arange(len(harvest['cutting_level'])):
    if harvest['cutting_level'][i] == '002 >8cm':
        worm_protection_cutting_level += is_grass * \
            1/len(harvest['cutting_level'])  # weighted by number of harvest events

logging.debug('Earthworm protection:')
logging.debug('cutting height > 8 cm: %s', worm_protection_cutting_level)
logging.debug('protective sowing: %s', c_protective_sowi)

sq_crop['c_worm_protection_cutting_level'] = worm_protection_cutting_level
sq_crop['c_protective_sowi'] = c_protective_sowi

# %% Earthworm and microorganism chemical disturbance =========================

evaluation_slurry_grassland = 0
evaluation_slurry_arable = 0
evaluation_ppp_grassland = 0
evaluation_ppp_arable = 0

# If more than three slurry events (grassland) => negative impact (-1)
if n_manure_l > 3:
    evaluation_slurry_grassland = -1*is_grass
# If more than one slurry event (arable areas) => negative impact (-1)
if n_manure_l > 1:
    evaluation_slurry_arable = -1*is_arable

# If more than zero ppp events (grassland or arable areas)
# => negative impact for earthworms and microorganisms (-1)
if n_ppp > 0:
    evaluation_ppp_grassland = -1 * is_grass
    evaluation_ppp_arable = -1 * is_arable

logging.debug('Earthworm and microorganisms chemical disturbance:')
logging.debug('Number of slurry applications, grassland: %d',
              np.array(n_manure_l*is_grass))
logging.debug('Evaluation of slurry applications, grassland: %i',
              evaluation_slurry_grassland)
logging.debug('Number of slurry applications, arable crops: %i',
              np.array(n_manure_l*is_arable))
logging.debug('Evaluation of slurry applications, arable crops: %i',
              evaluation_slurry_arable)
logging.debug('Number of ppp applications, grassland: %d',
              np.array(n_ppp*is_grass))
logging.debug('Evaluation of ppp applications, grassland: %i',
              evaluation_ppp_grassland)
logging.debug('Number of ppp applications, arable crops: %i',
              np.array(n_ppp*is_arable))
logging.debug('Evaluation of ppp applications, arable crops: %i',
              evaluation_ppp_arable)
logging.debug('')

sq_crop['c_evaluation_slurry_grassland'] = int(evaluation_slurry_grassland)
sq_crop['c_evaluation_slurry_arable'] = int(evaluation_slurry_arable)
sq_crop['c_evaluation_ppp_grassland'] = int(evaluation_ppp_grassland)
sq_crop['c_evaluation_ppp_arable'] = int(evaluation_ppp_arable)

# %% Impact assessment - addition of organic substance ========================

impact_assessment_os = dt.datetime.now(tz=None)
logging.info("Impact assessment organic substance amendment %s", impact_assessment_os)

org_subst_stable_kg = 0  # stable organic substance [kg]
org_subst_degradable_kg = 0  # degradable organic substance [kg]


# manure dry matter solid and liquid [kg DM/m3]/[kg DM/t]
# calculate from organic substance content from SALCAanimal with conversion factor
manure_dmc_kgpm3 = f_lman_kgOSpm3 * tab_pars['Value']['conv_osdm_manu']
manure_dmc_kgpt = f_sman_kgOSpt * tab_pars['Value']['conv_osdm_manu']
# iterate through solid manure applications
for i in range(n_manure_s):
    if manure_s['variable'][i] == 'solid_farm_manure':
        # if the dry matter content is > 100 kg/t (10%)
        if manure_dmc_kgpt >= 100:
            # applies to stable organic substance
            org_subst_stable_kg += manure_dmc_kgpt*manure_s['amount_t'][i]
        else:
            # applies to degradable organic substance
            org_subst_degradable_kg += manure_dmc_kgpt*manure_s['amount_t'][i]
    else:
        manure_dmc_kgpt = from_table(tab_manu,'AM: OS', 'NameEN',
                                     manure_s['variable'][i])
        # if the dry matter content is > 100 kg/t (10%)
        if manure_dmc_kgpt >= 100:
            # applies to stable organic substance
            org_subst_stable_kg += manure_dmc_kgpt*manure_s['amount_t'][i]
        else:
            # applies to degradable organic substance
            org_subst_degradable_kg += manure_dmc_kgpt*manure_s['amount_t'][i]
# iterate through liquid manure applications
for i in range(n_manure_l):
    if manure_l['variable'][i] == 'liquid_farm_manure':
        # if the dry matter content is > 100 kg/m3 (~10%)
        if manure_dmc_kgpm3 >= 100:
            # applies to stable organic substance
            org_subst_stable_kg += manure_dmc_kgpm3*manure_l['amount_m3'][i]
        else:
            # applies to degradable organic substance
            org_subst_degradable_kg += manure_dmc_kgpm3*manure_l['amount_m3'][i]
    else:
        manure_dmc_kgpm3 = from_table(tab_manu,'AM: OS', 'NameEN',
                                     manure_l['variable'][i])
        # if the dry matter content is > 100 kg/m3 (~10%)
        if manure_dmc_kgpm3 >= 100:
            # applies to stable organic substance
            org_subst_stable_kg += manure_dmc_kgpm3*manure_l['amount_m3'][i]
        else:
            # applies to degradable organic substance
            org_subst_degradable_kg += manure_dmc_kgpm3*manure_l['amount_m3'][i]

# conversion to kg/ha
org_subst_stable_kgpha = org_subst_stable_kg/c_ca_ha
org_subst_degradable_kgpha = org_subst_degradable_kg/c_ca_ha
# add the contribution from grazing (applies to the same area)
org_subst_stable_kgpha += tab_pars['Value']['org_stable_kgpLSUpa']/365*(
    np.sum(np.multiply(in_past_no_days, in_past_no_LSU)))
org_subst_degradable_kgpha += tab_pars['Value']['org_degradable_kgpLSUpa']/365*(
    np.sum(np.multiply(in_past_no_days, in_past_no_LSU)))

logging.debug('Applied organic substance:')
logging.debug('Stable organic substance: %f kg/ha', org_subst_stable_kgpha)
logging.debug('Degradable organic substance: %f kg/ha', org_subst_degradable_kgpha)
logging.debug('')

sq_crop['c_org_subst_stable_kgpha'] = org_subst_stable_kgpha
sq_crop['c_org_subst_degradable_kgpha'] = org_subst_degradable_kgpha

# %% Impact assessment - Organic pollutants ===================================

impact_assessment_op = dt.datetime.now(tz=None)
logging.info("Impact Assessment organic pollutants %s", impact_assessment_op)

# threshold values for organic pollutant content of soil
op_threshold = np.array([5,  # PCDD/PCDF [ng toxic equivalents (TEQ) kg-1 DM]
                         1,  # PAH [mg kg-1 DM]
                         0.2])  # PCB [mg kg-1 DM]

sampling_depth_m = 0.2  # sampling depth [m]

# threshold values for arable or grassland
op_threshold_arable = (c_ca_ha
                          * Factors.ha2m2
                          * sampling_depth_m
                          * fi_soil_kgpm3
                          * op_threshold
                          * is_arable
                          )
op_threshold_grass = (c_ca_ha
                         * Factors.ha2m2
                         * sampling_depth_m
                         * fi_soil_kgpm3
                         * op_threshold
                         * is_grass
                         )

# annual input
op_input = np.array([
    soil_PCDD_PCDF,
    soil_PAH,
    soil_PCB])
# time until the threshold value is reached with the current input rate [a]
time_to_threshold_arable_a = np.full(len(op_input), fill_value = np.nan)
time_to_threshold_grass_a = np.full(len(op_input), fill_value = np.nan)

# if there are no organic pollutants, a default number of years is returned
# to avoid a division by zero
op_default_a = 30000  # > 300 y -> evaluation will be 0

for j, op_input_j in enumerate(op_input):
    if op_input_j > 0:
        time_to_threshold_arable_a[j] = op_threshold_arable[j] / op_input_j
        time_to_threshold_grass_a[j] = op_threshold_grass[j] / op_input_j
    elif op_input_j == 0:
        time_to_threshold_arable_a[j] = op_default_a
        time_to_threshold_grass_a[j] = op_default_a

logging.debug('Organic pollutant, remaining years until reaching threshold')
logging.debug('Grassland:')
logging.debug('PCDD/PCDF: %f years', time_to_threshold_grass_a[0])
logging.debug('PAH: %f years', time_to_threshold_grass_a[1])
logging.debug('PCB: %f years', time_to_threshold_grass_a[2])
logging.debug('')
logging.debug('Arable crop:')
logging.debug('PCDD/PCDF: %f years', time_to_threshold_arable_a[0])
logging.debug('PAH: %f years', time_to_threshold_arable_a[1])
logging.debug('PCB: %f years', time_to_threshold_arable_a[2])
logging.debug('')

# time to threshold for organic pollutant concentrations
sq_crop['c_ttt_grass_pcdd_pcdf_a'] = time_to_threshold_grass_a[0]
sq_crop['c_ttt_grass_pah_a'] = time_to_threshold_grass_a[1]
sq_crop['c_ttt_grass_pcb_a'] = time_to_threshold_grass_a[2]

sq_crop['c_ttt_arable_pcdd_pcdf_a'] = time_to_threshold_arable_a[0]
sq_crop['c_ttt_arable_pah_a'] = time_to_threshold_arable_a[1]
sq_crop['c_ttt_arable_pcb_a'] = time_to_threshold_arable_a[2]

# %% Impact assessment - pH increase ==========================================

impact_assessment_ph = dt.datetime.now(tz=None)
logging.info("Impact Assessment pH increase %s", impact_assessment_ph)

if fi_pH < 6.2:
    pH_lime_arable = is_arable * lime_10dt
    pH_lime_grass = is_grass * lime_10dt
else:
    pH_lime_arable = 0
    pH_lime_grass = 0
logging.debug('pH increase')
logging.debug('Arable area with pH < 6.2, lime applied: %i', pH_lime_arable)
logging.debug('Grassland with pH < 6.2, lime applied: %i', pH_lime_grass)
logging.debug('')

sq_crop['c_pH_lime_arable'] = int(pH_lime_arable)
sq_crop['c_pH_lime_grass'] = int(pH_lime_grass)

# %% Impact assessment - Earthworms, physical disturbance =====================

impact_assessment_pd = dt.datetime.now(tz=None)
logging.info("Impact Assessment physical disturbance %s", impact_assessment_pd)

ew_phys_crops_list = ['04_root_01_Potatoes:_storage,_table,_industry,_fodder',
                      '04_root_02_Early_potatoes',
                      '04_root_04_Sugar_beed'
                      '04_root_05_Fodder_Beet']
# harvest factor for physical disturbance of earthworms
ew_phys_harvest = 0
if crop in ew_phys_crops_list:
    ew_phys_harvest = 1.5

if f_climate_zone == 'B':
    # the same table is used for zones A and B, but only indicated
    # in the table by A
    f_climate_zone = 'A'

# physical disturbance from soil treatment
ew_phys_soil_treatment = 0
# 1 for every soil treatment in climate zones F or G
if f_climate_zone in ['F', 'G']:
    for date_soil in soil_treatment['date_dt']:
        ew_phys_soil_treatment += 1
# consult the table for climate zones A-E
else:
    ew_phys_soil_treatment = 0
    ew_doy_list = tab_earthworm['day'][tab_earthworm['Klimazone']
                                       == f_climate_zone]
    for date_soil in soil_treatment['date_dt']:
        ew_doy_code = np.max(ew_doy_list[ew_doy_list
                                         <= dt.datetime.timetuple(date_soil
                                                                  ).tm_yday])
        ew_phys_soil_treatment += tab_earthworm['Faktor'][(tab_earthworm['day']
                                                           == ew_doy_code)
                                                          & (tab_earthworm['Klimazone']
                                                             == f_climate_zone)
                                                          ].values[0]

# sum of both indexes
ew_phys_sum = ew_phys_harvest + ew_phys_soil_treatment

logging.debug('Earthworms, physical disturbance:')
logging.debug('Harvest: %f', ew_phys_harvest)
logging.debug('Soil treatments: %f', ew_phys_soil_treatment)
logging.debug('Sum: %f', ew_phys_sum)

sq_crop['c_ew_phys_sum'] = ew_phys_sum

# %% Impact assessment - Heavy metals =========================================

impact_assessment_hm = dt.datetime.now(tz=None)
logging.info("Impact Assessment heavy metals %s", impact_assessment_hm)

# Threshold value for hm content [mg/kgTS] of soil in order: Cadmium,
# Copper, Zinc, Lead, Nickel, Chromium, Mercury
hm_threshold_mgpkg = np.array([0.8, 40, 150, 50, 50, 50, 0.5])

# Sampling depth [m]
sampling_depth_m = 0.2

# Threshold values for hm [mg] for arable or grassland
hm_threshold_arable_mg = (c_ca_ha
                          * Factors.ha2m2
                          * sampling_depth_m
                          * fi_soil_kgpm3
                          * hm_threshold_mgpkg
                          * is_arable
                          )
hm_threshold_grass_mg = (c_ca_ha
                         * Factors.ha2m2
                         * sampling_depth_m
                         * fi_soil_kgpm3
                         * hm_threshold_mgpkg
                         * is_grass
                         )

# Annual hm input [mg/a], from SALCAheavymetal
hm_input_mgpa = np.array([
    soil_Cd_mgpa,
    soil_Cu_mgpa,
    soil_Zn_mgpa,
    soil_Pb_mgpa,
    soil_Ni_mgpa,
    soil_Cr_mgpa,
    soil_Hg_mgpa])
# Time until the threshold value is reached with the current input rate [a]
time_to_threshold_arable_a = np.zeros(7)
time_to_threshold_grass_a = np.zeros(7)

# if there is no input, a default number of years is returned.
hm_default_a = 30000

for j in range(7):
    if hm_input_mgpa[j] > 0:
        time_to_threshold_arable_a[j] = hm_threshold_arable_mg[j] / \
            hm_input_mgpa[j]
        time_to_threshold_grass_a[j] = hm_threshold_grass_mg[j] / \
            hm_input_mgpa[j]
    else:
        time_to_threshold_arable_a[j] = hm_default_a
        time_to_threshold_grass_a[j] = hm_default_a

logging.debug('Heavy metal, remaining years until reaching threshold')
logging.debug('Grassland:')
logging.debug('Cd: %i years', time_to_threshold_grass_a[0])
logging.debug('Cu: %i years', time_to_threshold_grass_a[1])
logging.debug('Zn: %i years', time_to_threshold_grass_a[2])
logging.debug('Pb: %i years', time_to_threshold_grass_a[3])
logging.debug('Ni: %i years', time_to_threshold_grass_a[4])
logging.debug('Cr: %i years', time_to_threshold_grass_a[5])
logging.debug('Hm: %i years', time_to_threshold_grass_a[6])
logging.debug('')
logging.debug('Arable crop:')
logging.debug('Cd: %i years', time_to_threshold_arable_a[0])
logging.debug('Cu: %i years', time_to_threshold_arable_a[1])
logging.debug('Zn: %i years', time_to_threshold_arable_a[2])
logging.debug('Pb: %i years', time_to_threshold_arable_a[3])
logging.debug('Ni: %i years', time_to_threshold_arable_a[4])
logging.debug('Cr: %i years', time_to_threshold_arable_a[5])
logging.debug('Hg: %i years', time_to_threshold_arable_a[6])
logging.debug('')

# time to threshold for heavy meatal concentrations
sq_crop['c_ttt_grass_cd_a'] = time_to_threshold_grass_a[0]
sq_crop['c_ttt_grass_cu_a'] = time_to_threshold_grass_a[1]
sq_crop['c_ttt_grass_zn_a'] = time_to_threshold_grass_a[2]
sq_crop['c_ttt_grass_pb_a'] = time_to_threshold_grass_a[3]
sq_crop['c_ttt_grass_ni_a'] = time_to_threshold_grass_a[4]
sq_crop['c_ttt_grass_cr_a'] = time_to_threshold_grass_a[5]
sq_crop['c_ttt_grass_hg_a'] = time_to_threshold_grass_a[6]

sq_crop['c_ttt_arable_cd_a'] = time_to_threshold_arable_a[0]
sq_crop['c_ttt_arable_cu_a'] = time_to_threshold_arable_a[1]
sq_crop['c_ttt_arable_zn_a'] = time_to_threshold_arable_a[2]
sq_crop['c_ttt_arable_pb_a'] = time_to_threshold_arable_a[3]
sq_crop['c_ttt_arable_ni_a'] = time_to_threshold_arable_a[4]
sq_crop['c_ttt_arable_cr_a'] = time_to_threshold_arable_a[5]
sq_crop['c_ttt_arable_hg_a'] = time_to_threshold_arable_a[6]

# %%  Impact assessment - Soil compaction - treatments ========================

impact_assessment_tr = dt.datetime.now(tz=None)
logging.info("Impact Assessment Soil compaction: %s", impact_assessment_tr)

# number of treatments
n_treatments = len(treatment_maco_list)

logging.debug('Verdichtungsrisiko durch Befahrungen')
# evaluation of treatments
tr_evaluation = np.zeros([n_treatments])
# ideal fraction [%/100] of the area with direct contact to the tyres
mp_worked_area_frac = np.zeros([n_treatments])
# maximum pressure on an axle [kPa]
soil_pressure_max_kPa = np.zeros([n_treatments])
# iterate through treatments
for i, mc in enumerate(treatment_maco_list):
    logging.debug('Treatment %i:', i)
    if mc in mc_id:
        # evaluate the current treatment
        [tr_evaluation[i],
            mp_worked_area_frac[i], soil_pressure_max_kPa[i]
         ] = Treatment_evaluation(tr_month[i],
                                  tr_weight_kg[i],
                                  tr_axle_load_distr[i],
                                  tr_tyre_diam_m[i],
                                  tr_tyre_width_m[i],
                                  tr_swath_m[i],
                                  tr_soil_state[i],
                                  fi_soil_depth_cm,
                                  fi_soil_type,
                                  f_climate_type)
        logging.debug('Fraction of worked area: %f', mp_worked_area_frac[i])
        logging.debug('Maximum soil pressure: %f kPa', soil_pressure_max_kPa[i])
        logging.debug('Evaluation: %i', tr_evaluation[i])
        logging.debug('')
    else:
        logging.debug("Treatment with no machine combination match: mc = %s\n", mc)

# sum of the evaluations per crop
tr_evaluation_crop = np.sum(tr_evaluation)
logging.debug('Evaluation Sum: %f', tr_evaluation_crop)
logging.debug('')

sq_crop['c_tr_evaluation'] = tr_evaluation_crop

# %%  Impact assessment - Soil compaction - grazing ===========================

impact_assessment_gr = dt.datetime.now(tz=None)
logging.info("Impact Assessment Soil compaction (grazing): %s", impact_assessment_gr)

# number of grazing events
n_events = len(in_past_no_days)

logging.debug('Soil compaction risk from grazing')
logging.debug('Number of grazing events on the crop: %d', n_events)
# evaluation of events
graz_evaluation = np.zeros(n_events)
# percentage of trampled area [%]
trampled_area_perc = np.zeros(n_events)
# soil pressure under the claws [kPa]
soil_pressure_kPa = np.zeros(n_events)
# iterate through events (implemented as seasons)
for i in range(n_events):
    # evaluate the current event
    # more variables could be specified to avoid using default values
    [trampled_area_perc[i], soil_pressure_kPa[i]
     ] = grazing_evaluation_prep(past_d = in_past_no_days[i],  # grazing period [days]
                                 past_h = in_past_h[i],  # daily grazing hours [hours]
                                 head = in_past_no_LSU[i],  # number of animals
                                 area = c_ca_ha,  # pasture area [ha]
                                 anim_type = in_past_type[i])

# aggregation of the evaluations per crop
trampled_area_perc_total = np.sum(trampled_area_perc)
if n_events > 0:
    soil_pressure_kPac_average = np.average(soil_pressure_kPa, weights = trampled_area_perc)
else:
    soil_pressure_kPac_average = 0
graz_evaluation = compaction_evaluation(trampled_area_perc_total,
                                        soil_pressure_kPac_average)
logging.debug('Percentage of trampled area: %f', trampled_area_perc_total)
logging.debug('Soil pressure: %f kPa', soil_pressure_kPac_average)
logging.debug('Evaluation: %f\n', graz_evaluation)

sq_crop['c_graz_evaluation'] = graz_evaluation

# %% export output ============================================================

sq_crop['c_is_arable'] = int(is_arable)
sq_crop['c_is_grass'] = int(is_grass)

"""
sq_crop['c_crop_rotation_grass']
sq_crop['c_crop_rotation_arable']
sq_crop['c_soil_texture_hres_frac']
sq_crop['c_humus_balance_net_kg']
sq_crop['c_humus_balance_gross_kgpha']
sq_crop['c_worm_protection_cutting_level']
sq_crop['c_protective_sowi']
sq_crop['c_evaluation_slurry_grassland']
sq_crop['c_evaluation_slurry_arable']
sq_crop['c_evaluation_ppp_grassland']
sq_crop['c_evaluation_ppp_arable']
sq_crop['c_org_subst_stable_kgpha']
sq_crop['c_org_subst_degradable_kgpha']
sq_crop['c_pH_lime_arable']
sq_crop['c_pH_lime_grass']
sq_crop['c_ew_phys_sum']
sq_crop['c_ttt_grass_pcdd_pcdf_a']
sq_crop['c_ttt_grass_pah_a']
sq_crop['c_ttt_grass_pcb_a']
sq_crop['c_ttt_arable_pcdd_pcdf_a']
sq_crop['c_ttt_arable_pah_a']
sq_crop['c_ttt_arable_pcb_a']
sq_crop['c_ttt_grass_cd_a']
sq_crop['c_ttt_grass_cu_a']
sq_crop['c_ttt_grass_zn_a']
sq_crop['c_ttt_grass_pb_a']
sq_crop['c_ttt_grass_ni_a']
sq_crop['c_ttt_grass_cr_a']
sq_crop['c_ttt_grass_hg_a']
sq_crop['c_ttt_arable_cd_a']
sq_crop['c_ttt_arable_cu_a']
sq_crop['c_ttt_arable_zn_a']
sq_crop['c_ttt_arable_pb_a']
sq_crop['c_ttt_arable_ni_a']
sq_crop['c_ttt_arable_cr_a']
sq_crop['c_ttt_arable_hg_a']
sq_crop['c_tr_evaluation']
sq_crop['c_graz_evaluation']
sq_crop['c_is_arable']
sq_crop['c_is_grass']
"""

out.c_sq_output = js.dumps(sq_crop)

# %% end sequence =============================================================

logging.info('End SALCAsoilquality crop')

end = dt.datetime.now(tz=None)
logging.info(end)

diff = end - start
logging.info("Running time: %s", diff)
logging.info('')

