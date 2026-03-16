# -*- coding: utf8 -*-
from resdata.summary import Summary
import pandas as pd


def read_unsmry(casename):
    """
    Read Eclipse summary file using ResData.
    Returns: (DataFrame, wells_list)
    """
    # Remove extension if present
    if casename.endswith(('.SMSPEC', '.DATA')):
        casename = casename.rsplit('.', 1)[0]
    
    # Load summary
    smry = Summary(casename)
    df = smry.pandas_frame()
    
    # Handle DATE column or index
    if 'DATE' in df.columns:
        date_data = df['DATE']
        df = df.drop('DATE', axis=1)
    else:
        date_data = df.index
        df = df.reset_index(drop=True)
    
    # Extract wells and build multi-index columns
    wells_list = []
    keywords = []
    wgnames = []
    nums = []
    units = []
    
    # Special keywords that should have empty wgname
    time_keywords = {'DAY', 'MONTH', 'YEAR'}
    
    for col in df.columns:
        # Parse column format from ResData
        parts = col.split(':')
        keyword = parts[0]
        
        # Special handling for time-related keywords
        if keyword in time_keywords:
            wgname = ''
            num = 0
        # Handle different column naming conventions
        elif len(parts) == 1:
            # No colon = field-level keyword
            # field keywords show as 'FIELD'
            wgname = 'FIELD'
            num = 0
        else:
            identifier = parts[1]
            
            # Map FIELD to legacy format
            if identifier == 'FIELD':
                wgname = 'FIELD'
                num = 0
            # Handle region numbers (e.g., ROIP:1, RGIP:1)
            # In previous format, regions show as ':+:+:+:+' with num=region_number
            elif identifier.isdigit():
                wgname = ':+:+:+:+'
                num = int(identifier)
            # Handle group names (e.g., GROUP 1)
            elif 'GROUP' in identifier.upper():
                wgname = identifier
                # Extract group number if present
                num = 0
                try:
                    group_parts = identifier.split()
                    if len(group_parts) > 1 and group_parts[-1].isdigit():
                        num = int(group_parts[-1])
                except:
                    num = 0
            # Well names
            else:
                wgname = identifier
                num = 0
                if wgname not in wells_list:
                    wells_list.append(wgname)
        
        keywords.append(keyword)
        wgnames.append(wgname)
        nums.append(num)
        units.append(smry.unit(col) if hasattr(smry, 'unit') else '')
    
    # Create multi-index columns
    df.columns = pd.MultiIndex.from_arrays(
        [keywords, wgnames, nums, units],
        names=['keyword', 'wgname', 'num', 'unit']
    )
    
    # Set date index
    df.index = pd.to_datetime(date_data)
    df.index.name = 'date'

    # AUTO-CORRECT YEAR OFFSET
    if 'YEAR' in df.columns.get_level_values('keyword'):
        year_col = df.xs('YEAR', level='keyword', axis=1).iloc[:, 0]
        year_shift = df.index[0].year - int(year_col.iloc[0])
        if year_shift != 0:
            df.index = df.index - pd.DateOffset(years=year_shift)
    
    
    return df, wells_list