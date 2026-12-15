# SEND provision:
# •	We could also look at children who are new to the data or no longer appear in the following year, so we can separate these from children whose provision has actually changed.
# SEN needs:
# •	We could look at whether certain needs are more commonly associated with changes in provision at particular year groups. I think the SEN needs extract links to Pupil on Roll through 'pupilonrolltableid'.
# •	We would need to ensure we are look at the 'sentyperank' to use the primary need (1) not the secondary need (2).

# DONE
# Provision by year
# Transitions by year
# FIrst/last apppearance in data - can be used to determine when children no longer appear in data
# adds school types via schoolcensus.csv
# add entry/exit year in enriched pupils df

# Measures done:
# Transitions by year and school year
# Need by year and school year
# Entries and exits from the data by year

# TODO
#Total children per year column
# fix incorrect calculations
# duplicate provision_by_ncyear_transfer to be from rather than current in val 2 col


import pandas as pd
import numpy as np
import datetime as dt

import zipfile

import streamlit as st


from io import BytesIO

import xml.etree.ElementTree as ET
import time

from enum import Enum
from dateutil.relativedelta import relativedelta

from pyodide.http import open_url

import plotly.express as px
from plotly.subplots import make_subplots
import plotly.graph_objects as go

st.set_page_config(layout="wide")

# enriched_cols_to_keep = [
#     upn	
#     formerupn	
#     surname	
#     forename	
#     middlenames	
#     formersurname	
#     dob	
#     entrydate	
#     leavingdate	
#     parttime	
#     termlysessionspossible	
#     moveonrollflag	
#     uniquelearnernumber	
#     sex	ethnicity	
#     language	
#     boarder	
#     Academy or LA	
#     Original 
#     Table	
#     year	
#     preferredsurname	
#     schoollunchtaken	
#     senunitindicator	
#     resourcedprovisionindicator	
#     missingaddress	
#     hoursatsetting	
#     fundedhours	
#     extendedhours	
#     expandedhours	
#     eligibilitycode	
#     dafindicator	
#     duplicatenotfunded	
#     moveoffrollflag	
#     topupfunding	
#     unitcontacttime	
#     yssa	
#     enrolstatus	
#     classtype	
#     ncyearactual	
#     senprovision	
#     servicechild	
#     youngcarer	
#     plaa	
#     eyppr	
#     eyppbf
#     prevurn	
#     apreason	
#     senprovisionentry
#     sentyperank	
#     sentype	
#     term	
#     collection	
#     name	
#     referencedate	
#     sourcelevel	
#     estab
#     First appearance	
#     Last appearance	
#     age on entry date	
#     ncyear_int	
#     URN	
#     TypeOfEstablishment (name)	
#     senprovision_next	
#     senprovision_prev	
#     transition (this to next)	
#     transition (last to this)
# ]

def read_lookups():
    """Reads lookups for the URN

    Input data will need to be updated as URNs change

    We need to use open_url from pyodide so we can open https urls.
    """
    urn_url = open_url(
        "https://raw.githubusercontent.com/data-to-insight/patch/refs/heads/main/apps/015_SEN2_app/urn_ukprn_lookups.csv"
    )

    urn_ukprn_lookups = pd.read_csv(urn_url)

    # Turn the dfs into dictionaries for easier mapping rather than merging in the
    # relevant function
    # urn_lookup = dict(
    #     zip(
    #         urn_ukprn_lookups["URN"].astype("float"),
    #         urn_ukprn_lookups["TypeOfEstablishment (name)"],
    #     )
    # )

    return urn_ukprn_lookups


def year_as_ints(ncyear):
    if ncyear == "R":
        return 0
    if ncyear == "N2":
        return -1
    if ncyear == "N1":
        return -2
    if ncyear == "E2":
        return -3
    if ncyear == "E1":
        return -4
    elif (pd.isna(ncyear)) | (ncyear == "nan"):
        return pd.NA
    else:
        return int(ncyear)


def determine_school_year_entry(entry):
    if entry.month >= 9:
        entry_year = entry.year
    elif entry.month < 9:
        entry_year = entry.year - 1

    entry_date = pd.to_datetime(f"01/09/{entry_year}", format="%d/%m/%Y")

    return entry_date


def determine_school_year(row):
    start_date_school_year_start_of_entry = determine_school_year_entry(
        row["entrydate_dt"]
    )
    age_at_school_year_start_of_entry = (
        start_date_school_year_start_of_entry - row["dob_dt"]
    ) / pd.Timedelta(days=365.25)

    school_year = int(age_at_school_year_start_of_entry - 4)

    return school_year


def find_first_last_last_appearance(df):
    """Find first year a child appears, find final year a child appears
    Sort by child and date - for duplicates in child one keep first, one keep last
    rename year column first/last appearance
    for each child merge it back to original table"""
    df.sort_values(["upn", "year"], inplace=True, ascending=True)

    first_appearance = df.drop_duplicates("upn", keep="first")
    last_appearance = df.drop_duplicates("upn", keep="last")

    first_appearance.rename(columns={"year": "First appearance"}, inplace=True)
    last_appearance.rename(columns={"year": "Last appearance"}, inplace=True)

    df = df.merge(
        first_appearance[["upn", "First appearance"]], how="left", on="upn"
    )
    df = df.merge(last_appearance[["upn", "Last appearance"]], how="left", on="upn")

    return df

def calculate_first_last_appearances(df):
    df = df.drop_duplicates("upn", keep="first")

    df_first = (
        df.groupby("First appearance")
        .size()
        .to_frame("Number of children")
        .reset_index()
    )
    df_first["Percentage of children per year"] = (
        df_first["Number of children"] / df_first["Number of children"].sum()
    ) * 100
    df_first[["year", "ncyear_int"]] = "N/A", "N/A"
    melted_first = df_first.melt(
        id_vars=[
            "year",
            "ncyear_int",
            "Number of children",
            "Percentage of children per year",
        ],
        var_name="Measure 1",
        value_name="Value 1",
    )

    df_last = (
        df.groupby("Last appearance")
        .size()
        .to_frame("Number of children")
        .reset_index()
    )
    df_last["Percentage of children per year"] = (
        df_last["Number of children"] / df_last["Number of children"].sum()
    ) * 100
    df_last[["year", "ncyear_int"]] = "N/A", "N/A"
    melted_last = df_last.melt(
        id_vars=[
            "year",
            "ncyear_int",
            "Number of children",
            "Percentage of children per year",
        ],
        var_name="Measure 1",
        value_name="Value 1",
    )

    output_df = pd.concat([melted_first, melted_last])
    output_df = output_df[
        [
            "year",
            "ncyear_int",
            "Measure 1",
            "Value 1",
            "Number of children",
            "Percentage of children per year",
        ]
    ]

    # output_df = final_df.merge(
    #     final_df[["Measure", "Value"]], how="left", right_index=True, left_index=True
    # )
    # df_first = make_data_tables(df, "ncyear_int", "First appearance")
    # df_last = make_data_tables(df, "ncyear_int", "Last appearance")

    return output_df

def make_data_tables(
    df,
    cols_list,
):

    cols_list.append("year")
    df_counts = (
        df.groupby(cols_list)
        .size()
        .to_frame("Number of children")
        .reset_index()
    )

    final_df = pd.DataFrame()
    for year in df_counts["year"].unique():
        sub_df = df_counts[df_counts["year"] == year]
        sub_df["Percentage of children per year"] = (
            sub_df["Number of children"] / sub_df["Number of children"].sum()
        ) * 100

        final_df = pd.concat([final_df, sub_df])

    if len(cols_list) == 3:
        final_df['Measure 1'] = cols_list[1]
        final_df.rename(columns={cols_list[1]:"Value 1"}, inplace=True)
        final_df["Measure 2"], final_df["Value 2"] = "N/A", "N/A"

    elif len(cols_list) == 4: 
        final_df['Measure 1'] = cols_list[1]
        final_df.rename(columns={cols_list[1]:"Value 1"}, inplace=True)
        final_df['Measure 2'] = cols_list[2]
        final_df.rename(columns={cols_list[2]:"Value 2"}, inplace=True)
    
    final_df = final_df[
        [
            "year",
            "ncyear_int",
            "Measure 1",
            "Measure 2",
            "Value 1",
            "Value 2",
            "Number of children",
            "Percentage of children per year",
        ]
    ]
    return final_df


def find_transition_next(row):
    if row["upn"] == row["upn_next"]:
        return row["senprovision_next"]
    else:
        return "No next transition"


def find_transition_prev(row):
    if row["upn"] == row["upn_prev"]:
        return row["senprovision_prev"]
    else:
        return "No previous transition"


def make_transition_tables(df):
    # Use an apply to find the child's next year of schooling and find what the provision was that year
    # Sort by ncyearactual, then for each row find the row that is ncyearactual+1/-1 (how does this work for reception etc)

    transition_table = df[df["ncyear_int"].notna()][
        ["upn", "ncyear_int", "senprovision", "year"]
    ].copy()
    # transition_table = df

    transition_table["senprovision"].fillna("No provision", inplace=True)
    transition_table["senprovision"] = transition_table["senprovision"].apply(lambda x: "No provision" if x == "nan" else x)
    transition_table.sort_values(["upn", "year"], inplace=True)
    transition_table.drop_duplicates(["upn", "year"], inplace=True, keep="first")
    transition_table.reset_index(inplace=True, drop=True)

    trans_shifted_next = transition_table.shift(-1)
    trans_shifted_prev = transition_table.shift(1)

    transition_table = transition_table.merge(
        trans_shifted_next,
        how="left",
        left_index=True,
        right_index=True,
        suffixes=["", "_next"],
    )
    transition_table = transition_table.merge(
        trans_shifted_prev,
        how="left",
        left_index=True,
        right_index=True,
        suffixes=["", "_prev"],
    )

    transition_table = transition_table[
        ~(transition_table["year"] == transition_table["year_next"])
        & ~(transition_table["year"] == transition_table["year_prev"])
    ]

    transition_table["senprovision_next"] = transition_table.apply(
        find_transition_next, axis=1
    )
    transition_table["senprovision_prev"] = transition_table.apply(
        find_transition_prev, axis=1
    )

    transition_table = transition_table[
        [
            "upn",
            "year",
            "ncyear_int",
            "senprovision",
            "senprovision_next",
            "senprovision_prev",
        ]
    ]

    transition_table["transition (this to next)"] = transition_table.apply(
        lambda x: f'{x["senprovision"]} -> {x["senprovision_next"]}', axis=1
    )

    transition_table["transition (last to this)"] = transition_table.apply(
        lambda x: f'{x["senprovision_prev"]} -> {x["senprovision"]}', axis=1
    )


    return transition_table

# @st.cache_data
def enrich_pupils_df(df):
    df = df.loc[:,~df.columns.str.startswith('_sn')]
    df = df.loc[:,~df.columns.str.startswith('_apd')]
    df = find_first_last_last_appearance(df)
    df["dob"] = df["dob"].str.split(" ").str[0]
    df["dob_dt"] = pd.to_datetime(df["dob"], format="%Y-%b-%d")

    df["entrydate"] = df["entrydate"].str.split(" ").str[0]
    df["entrydate_dt"] = pd.to_datetime(df["entrydate"], format="%Y-%b-%d")

    df["age on entry date"] = (df["entrydate_dt"] - df["dob_dt"]) / pd.Timedelta(
        days=365.25
    )
    df["age on entry date"] = df["age on entry date"].astype("int")

    df["ncyearactual"] = df["ncyearactual"].astype("str")

    df["ncyear_int"] = df["ncyearactual"].apply(year_as_ints)

    urn_lookups = read_lookups()

    df = df.merge(
        urn_lookups[["URN", "TypeOfEstablishment (name)"]],
        how="left",
        left_on="urn",
        right_on="URN",
    )

    return df

st.title("Longitudinal tracking tool")

st.markdown(
    "[![Foo](https://github.com/data-to-insight/patch/blob/main/docs/img/contribute.png?raw=true)](https://www.datatoinsight.org/patch) \
             [![Foo](https://github.com/data-to-insight/patch/blob/main/docs/img/viewthecodeimage.png?raw=true)](https://github.com/data-to-insight/patch/blob/main/apps/015_SEN2_app/sen2_app.py)"
)

input_files_LA = st.file_uploader(
    "Upload ONLY LA maintained CSV files here",
    accept_multiple_files=True,
)

input_files_AC = st.file_uploader(
    "Upload ONLY Academy maintained CSV files here",
    accept_multiple_files=True,
)
if st.button("Start processing"):
    st.write("Processing begun, this may take some time")

    # Read in all input files using zipfile and add to relevant dictionary
    if (input_files_LA[0].name[-4:] == ".zip") | (
        input_files_AC[0].name[-4:] == ".zip"
    ):
        st.write("ZIP files detected, please upload CSVs")
        st.stop()
    if input_files_LA[0].name[-4:] == ".csv":
        la_dfs = {}
        st.write("LA CSVs detected, proceeding with processing")
    if input_files_AC[0].name[-4:] == ".csv":
        ac_dfs = {}
        st.write("AC CSVs detected, proceeding with processing")

    for file in input_files_LA:
        la_dfs[file.name[:-4]] = pd.read_csv(file)
    st.write("LA maintained files read")
    for file in input_files_AC:
        ac_dfs[file.name[:-4]] = pd.read_csv(file)
    st.write("AC maintained files read")
    if (ac_dfs == False) & (la_dfs == False):
        st.write(
            "LA and AC files not both detected in upload, please check uploads and try again"
        )
    if ac_dfs == False:
        st.write("AC file not detected in upload")
    if la_dfs == False:
        st.write("LA file not detected in upload")

    del input_files_LA
    del input_files_AC

    # if input_files:
    #     # Emptry dicts to store academy and LA files
    #     ac_dfs = {}
    #     la_dfs = {}
    #     st.write("line 138")
    #     # Read in all input files using zipfile and add to relevant dictionary
    #     if input_files[0].name[-4:] == ".zip":
    #         for file in input_files:
    #             zip_file = zipfile.ZipFile(file)
    #             temp_dict = {
    #                 text_file.filename: pd.read_csv(zip_file.open(text_file.filename))
    #                 for text_file in zip_file.infolist()
    #                 if text_file.filename.endswith(".csv")
    #                 }
    #             if "AC" in file.name:
    #                 ac_dfs.update(temp_dict)
    #             if "LA" in file.name:
    #                 la_dfs.update(temp_dict)
    #             elif ("LA" not in file.name) & ("AC" not in file.name):
    #                 st.write(
    #                     "File detected without LA or AC in file name, please check file names and re-upload"
    #                 )

    #     if (ac_dfs == False) & (la_dfs == False):
    #         st.write(
    #             "LA and AC zip files not both detected in upload, please check uploads and try again"
    #         )
    #         if ac_dfs == False:
    #             st.write("AC file not detected in upload")
    #         if la_dfs == False:
    #             st.write("LA file not detected in upload")
    #     else:
    #         del input_files

    # Empty objects to store data
    dfs = {}
    for item in [
        "approvisiondetailoffroll",
        "approvisiondetailonroll",
        "pupilnolongeronroll",
        "pupilonroll",
        "senneeds",
        "approvisiondetail",
        "pupils",
        "schoolcensus",
        "schoolcensus_multiyear",
    ]:
        dfs[item] = pd.DataFrame()
    for df_dict, institution_type in [(ac_dfs, "Academy"), (la_dfs, "LA")]:
        # st.write(f"Processing {institution_type}")
        for k, df in df_dict.items():
            table_name = k.split("_")[-1]
            year = k.split("-")[-1][:4]
            # st.write(f"Processing {table_name} for {year}")
            if any(
                elem in table_name
                for elem in [
                    "approvisiondetailoffroll",
                    "approvisiondetailonroll",
                    "pupilnolongeronroll",
                    "pupilonroll",
                    "senneeds",
                    "schoolcensus",
                ]
            ):

                df = df.rename(
                    columns={
                        "pupilonrolltableid": "roll_id",
                        "pupilnolongeronrolltableid": "roll_id",
                    }
                )

                df["Academy or LA"] = institution_type
                df["Original Table"] = table_name
                df["year"] = year

                dfs[table_name] = pd.concat([dfs[table_name], df])

                # Make multi year tables
                if any(
                    elem in table_name
                    for elem in [
                        "approvisiondetailoffroll",
                        "approvisiondetailonroll",
                    ]
                ):
                    dfs["approvisiondetail"] = pd.concat([dfs["approvisiondetail"], df])
                elif any(
                    elem in table_name
                    for elem in [
                        "pupilnolongeronroll",
                        "pupilonroll",
                    ]
                ):
                    dfs["pupils"] = pd.concat([dfs["pupils"], df])
                elif "senneeds" in table_name:
                    dfs["senneeds"] = pd.concat([dfs["senneeds"], df])
                elif "schoolcensus" in table_name:
                    dfs["schoolcensus_multiyear"] = pd.concat(
                        [dfs["schoolcensus_multiyear"], df]
                    )

    enriched_pupils_df = dfs["pupils"].merge(
        dfs["approvisiondetail"],
        how="left",
        on=["roll_id", "year"],
        suffixes=["", "_apd"],
    )
    enriched_pupils_df = enriched_pupils_df.merge(
        dfs["senneeds"], how="left", on=["roll_id", "year"], suffixes=["", "_sn"]
    )
    enriched_pupils_df = enriched_pupils_df.merge(
        dfs["schoolcensus_multiyear"],
        how="left",
        on=["sourceid", "year"],
        suffixes=["", "_sn"],
    )


    enriched_pupils_df = enrich_pupils_df(enriched_pupils_df)

    transition_tables = make_transition_tables(enriched_pupils_df)

    enriched_pupils_df = enriched_pupils_df.merge(transition_tables, how="left", on=["upn", "year"], suffixes=["", "_del"])

    # enriched_pupils_df = enriched_pupils_df[enriched_cols_to_keep]

    # Make data tables
    transitions_by_ncyear_to = make_data_tables(enriched_pupils_df, ["ncyear_int", "transition (this to next)"])
    transitions_by_ncyear_from = make_data_tables(enriched_pupils_df, ["ncyear_int", "transition (last to this)"])
    
    provision_by_ncyear = make_data_tables(
        enriched_pupils_df, ["ncyear_int", "senprovision"]
    )
    provision_by_ncyear_transfer_to = make_data_tables(
            enriched_pupils_df, ["ncyear_int", "transition (this to next)", "senprovision"]
        )
    provision_by_ncyear_transfer_from = make_data_tables(
            enriched_pupils_df, ["ncyear_int", "transition (last to this)", "senprovision"]
        )
    # st.table(provision_by_ncyear_transfer_from[provision_by_ncyear_transfer_from['year'] == '2025'])

    first_last_appearances_df = calculate_first_last_appearances(enriched_pupils_df)


    enriched_pupils_df_out = enriched_pupils_df.drop_duplicates(["upn", "year"], keep="first")
    output_csv = pd.concat(
        [transitions_by_ncyear_to, transitions_by_ncyear_from, provision_by_ncyear, first_last_appearances_df, provision_by_ncyear_transfer_to, provision_by_ncyear_transfer_from]
    )

    enriched_pupils_df.drop_duplicates(['upn', 'year', 'ncyear_int'])
    st.write("Finished processing")
    with st.expander("Download output:"):
        st.download_button(
            "Download output excel here",
            output_csv.to_csv(index=False),
            file_name="SEN2 tool output.csv",
        )

        st.download_button(
            "Download transition datae (all children all years)",
           transition_tables.to_csv(index=False),
            file_name="Transition data tables.csv",
        )

        st.download_button(
            "Download enriched data here (all children all years)",
            enriched_pupils_df_out.to_csv(index=False),
            file_name="Enrched data tables.csv",
        )


   
