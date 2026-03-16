import eclipse_parser as ec
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
import re


pd.set_option('display.max_columns', None)  # Show all columns
pd.set_option('display.max_rows', None) 

import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px


def extract_keyword_entity(col_tuple):
    """Extract keyword and entity from column tuple."""
    return col_tuple[0], col_tuple[1]


def find_matching_columns(df, base_keyword):
    """Find simulation and history columns for a given base keyword."""
    matches = {}
    hist_keyword = base_keyword + 'H'
    
    for col in df.columns:
        keyword, entity = extract_keyword_entity(col)
        
        if keyword == base_keyword:
            if entity not in matches:
                matches[entity] = {}
            matches[entity]['sim'] = col
            
        elif keyword == hist_keyword:
            if entity not in matches:
                matches[entity] = {}
            matches[entity]['hist'] = col
    
    matches = {k: v for k, v in matches.items() if 'sim' in v and 'hist' in v}
    return matches


def calculate_final_cumulative_comparison(df, sim_col, hist_col):
    """Compare final cumulative values."""
    sim_final = df[sim_col].iloc[-1]
    hist_final = df[hist_col].iloc[-1]
    
    if isinstance(sim_final, pd.Series):
        sim_final = sim_final.values[0]
    if isinstance(hist_final, pd.Series):
        hist_final = hist_final.values[0]
    
    difference = sim_final - hist_final
    percent_error = (difference / hist_final) * 100 if hist_final != 0 else np.nan
    
    return {
        'sim_final': sim_final,
        'hist_final': hist_final,
        'difference': difference,
        'percent_error': percent_error
    }


def calculate_timeseries_metrics(df, sim_col, hist_col):
    """Calculate time-series deviation metrics: RMSE, MAE, MAPE, std_dev."""
    try:
        sim_series = df[sim_col]
        hist_series = df[hist_col]
        
        if isinstance(sim_series, pd.DataFrame):
            sim_series = sim_series.iloc[:, 0]
        if isinstance(hist_series, pd.DataFrame):
            hist_series = hist_series.iloc[:, 0]
        
        sim_data = pd.Series(sim_series.values, index=sim_series.index)
        hist_data = pd.Series(hist_series.values, index=hist_series.index)

        sim_data = sim_data.replace([np.inf, -np.inf], np.nan)
        hist_data = hist_data.replace([np.inf, -np.inf], np.nan)
        
        valid_mask = (
            ~sim_data.isna() & 
            ~hist_data.isna() & 
            ~((sim_data == 0) & (hist_data == 0))
        )
        
        sim_valid = sim_data[valid_mask]
        hist_valid = hist_data[valid_mask]

        if len(sim_valid) < 2:
            return {'rmse': np.nan, 'mae': np.nan, 'mape': np.nan, 'std_dev': np.nan}
        
        errors = sim_valid.values - hist_valid.values
        rmse = np.sqrt(np.mean(errors**2))
        mae = np.mean(np.abs(errors))

        hist_thresh = 1e-2
        nonzero_mask = np.abs(hist_valid.values) > hist_thresh
        if np.sum(nonzero_mask) > 0:
            percent_errors = np.abs(errors[nonzero_mask] / hist_valid.values[nonzero_mask]) * 100
            mape = np.mean(percent_errors)
        else:
            mape = np.nan
        
        std_dev = np.std(errors, ddof=1) if len(errors) > 1 else np.nan
        
        return {'rmse': rmse, 'mae': mae, 'mape': mape, 'std_dev': std_dev}
        
    except Exception as e:
        print(f"Error in calculate_timeseries_metrics: {e}")
        return {'rmse': np.nan, 'mae': np.nan, 'mape': np.nan, 'std_dev': np.nan}

 
def compare_history_match(df, keywords_list):
    """Main function to compare simulation vs history for multiple keywords."""
    results = []

    for keyword in keywords_list:
        matches = find_matching_columns(df, keyword)

        if not matches:
            print(f"Warning: No matching history data found for {keyword}")
            continue

        for entity, cols in matches.items():
            sim_col = cols['sim']
            hist_col = cols['hist']
            kw, ent, num, unit = sim_col

            final_comp = calculate_final_cumulative_comparison(df, sim_col, hist_col)
            ts_metrics = calculate_timeseries_metrics(df, sim_col, hist_col)

            cum_error = abs(final_comp['difference'])
            sim_vs_hist = "higher" if final_comp['sim_final'] > final_comp['hist_final'] else "lesser"

            result = {
                'keyword': kw,
                'entity': ent,
                'unit': unit,
                'sim_final': final_comp['sim_final'],
                'hist_final': final_comp['hist_final'],
                'cum_error': cum_error,
                'sim_vs_hist': sim_vs_hist,
                'final_percent_error': abs(final_comp['percent_error']),
                'rmse': abs(ts_metrics['rmse']),
                'mae': abs(ts_metrics['mae']),
                'mape': abs(ts_metrics['mape']),
                'std_dev': abs(ts_metrics['std_dev'])
            }
            results.append(result)

    results_df = pd.DataFrame(results)

    if not results_df.empty:
        results_df['is_field'] = results_df['entity'] == 'FIELD'
        results_df = results_df.sort_values(['keyword', 'is_field', 'entity'],
                                           ascending=[True, False, True])
        results_df = results_df.drop('is_field', axis=1)

    return results_df


def generate_summary_statistics(results_df):
    """Generate summary statistics for the comparison results."""
    if results_df.empty:
        return pd.DataFrame()
    
    summary = results_df.groupby('keyword').agg({
        'final_percent_error': ['mean', 'std', 'min', 'max'],
        'mape': ['mean', 'std', 'min', 'max'],
        'rmse': ['mean', 'std', 'min', 'max']
    }).round(2)
    
    summary.columns = ['_'.join(col).strip() for col in summary.columns.values]
    summary = summary.reset_index()
    
    return summary


def extract_well_locations(filepath):
    """Extract well names and surface X, Y coordinates from Petrel well heads file."""
    wells = []
    
    with open(filepath, 'r') as f:
        in_data = False
        
        for line in f:
            line = line.strip()
            
            if not line or line.startswith('#'):
                continue
            
            if line.startswith('VERSION') or line.startswith('BEGIN HEADER'):
                continue
            if line.startswith('END HEADER'):
                in_data = True
                continue
            
            if in_data:
                parts = line.split()
                
                if len(parts) >= 5:
                    well_name = parts[0].strip('"')
                    
                    try:
                        surface_x = float(parts[3])
                        surface_y = float(parts[4])
                        
                        wells.append({
                            'well_name': well_name,
                            'surface_x': surface_x,
                            'surface_y': surface_y
                        })
                    except (ValueError, IndexError):
                        continue
    
    return pd.DataFrame(wells)


def plot_bubble_metric_vs_cumulative(
    results_df, 
    metric='mape', 
    cumulative='hist_final', 
    keyword=None,
    title=None, 
    save_html=None, 
    size='cum_error', 
    Max_y=None
):
    """Bubble scatter plot: metric vs cumulative value, color-coded by sim_vs_hist."""
    df = results_df.copy()
    if keyword:
        df = df[df['keyword'] == keyword]
    df = df.dropna(subset=[metric, cumulative, size, 'sim_vs_hist'])
    df = df[df['entity'] != 'FIELD']
    
    if df.empty:
        print(f"No data available for {metric} vs {cumulative}")
        return

    color_map = {'lesser': 'red', 'higher': 'steelblue'}
    df['color'] = df['sim_vs_hist'].map(color_map)

    if title is None:
        kw_str = f" ({keyword})" if keyword else ""
        title = f"{metric.upper()} vs {cumulative.replace('_', ' ').title()}{kw_str}"

    fig = px.scatter(
        df,
        x=cumulative,
        y=metric,
        color='sim_vs_hist',
        color_discrete_map=color_map,
        hover_name='entity',
        size=size,
        title=title,
        labels={'sim_vs_hist': 'Sim vs Hist'},
        range_y=[None, Max_y]
    )
    fig.update_traces(marker=dict(opacity=0.7, line=dict(width=1, color='DarkSlateGrey')))
    fig.update_layout(template='plotly_white')

    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")

    return fig


def plot_well_locations_with_error(
    results_df,
    metric='mape',
    keyword=None,
    title=None,
    save_html=None,
    size_scale=40,
    bubble_cap=None
):
    """Plot wells on a map with bubble size for error metric and color for sim_vs_hist."""
    df = results_df.copy()
    if keyword:
        df = df[df['keyword'] == keyword]
    df = df.dropna(subset=[metric, 'surface_x', 'surface_y', 'sim_vs_hist'])
    df = df[df['entity'] != 'FIELD']
    
    if df.empty:
        print(f"No data available for {metric} and {keyword}")
        return
 
    if bubble_cap is not None:
        df['bubble_size'] = df[metric].clip(upper=bubble_cap)
    else:
        df['bubble_size'] = df[metric]
 
    color_map = {'lesser': 'red', 'higher': 'steelblue'}
    
    if title is None:
        title = f"{metric.upper()} Bubble Map for Wells ({keyword})"
 
    fig = px.scatter(
        df,
        x='surface_x',
        y='surface_y',
        size='bubble_size',
        color='sim_vs_hist',
        color_discrete_map=color_map,
        hover_name='entity',
        text='entity',
        size_max=size_scale,
        title=title,
        labels={'surface_x': 'X', 'surface_y': 'Y', 'sim_vs_hist': 'Sim vs Hist'},
        custom_data=[df[metric], df['sim_vs_hist']]
    )
    fig.update_traces(
        marker=dict(opacity=0.7, line=dict(width=1, color='DarkSlateGrey')),
        textposition='top center',
        textfont=dict(size=9),
        hovertemplate="<b>%{hovertext}</b><br>X: %{x}<br>Y: %{y}<br>" +
                      f"{metric.upper()}: "+"%{customdata[0]:.2f}<br>Sim vs Hist: %{customdata[1]}<extra></extra>"
    )
    fig.update_layout(template='plotly_white', width=900, height=700)
 
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
 
    return fig


def plot_metric_vs_cumulative(
    results_df, 
    metric='mape', 
    cumulative='sim_final', 
    keyword=None, 
    title=None, 
    save_html=None
):
    """Scatter plot: metric vs cumulative value with well names on hover."""
    df = results_df.copy()
    
    if keyword:
        df = df[df['keyword'] == keyword]
    
    df = df.dropna(subset=[metric, cumulative])
    df = df[df['entity'] != 'FIELD']
    
    if df.empty:
        print(f"No data available for {metric} vs {cumulative}")
        return
    
    if title is None:
        kw_str = f" ({keyword})" if keyword else ""
        title = f"{metric.upper()} vs {cumulative.replace('_', ' ').title()}{kw_str}"
    
    fig = go.Figure()
    
    if df['keyword'].nunique() > 1:
        for kw in df['keyword'].unique():
            df_kw = df[df['keyword'] == kw]
            fig.add_trace(go.Scatter(
                x=df_kw[cumulative],
                y=df_kw[metric],
                mode='markers',
                name=kw,
                text=df_kw['entity'],
                hovertemplate='<b>%{text}</b><br>' +
                             f'{cumulative}: %{{x:,.0f}}<br>' +
                             f'{metric}: %{{y:.2f}}<extra></extra>',
                marker=dict(size=8, opacity=0.7)
            ))
    else:
        fig.add_trace(go.Scatter(
            x=df[cumulative],
            y=df[metric],
            mode='markers',
            text=df['entity'],
            hovertemplate='<b>%{text}</b><br>' +
                         f'{cumulative}: %{{x:,.0f}}<br>' +
                         f'{metric}: %{{y:.2f}}<extra></extra>',
            marker=dict(size=8, color='steelblue', opacity=0.7)
        ))
    
    fig.update_layout(
        title=title,
        xaxis_title=cumulative.replace('_', ' ').title(),
        yaxis_title=metric.upper(),
        hovermode='closest',
        template='plotly_white',
        showlegend=(df['keyword'].nunique() > 1)
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
    
    return fig


def plot_metric_bars(
    results_df, 
    metric='mape', 
    keyword=None, 
    n_wells=None,
    ascending=False, 
    title=None, 
    save_html=None, 
    sort_by='hist_final', 
    M_y=None
):
    """Bar plot of metric values sorted by cumulative value."""
    df = results_df.copy()
    
    if keyword:
        df = df[df['keyword'] == keyword]
    
    df = df.dropna(subset=[metric, sort_by])
    df = df[df['entity'] != 'FIELD']
    
    if df.empty:
        print(f"No data available for {metric}")
        return
    
    df = df.sort_values(sort_by, ascending=ascending)
    
    if n_wells:
        df = df.head(n_wells)
    
    if title is None:
        kw_str = f" ({keyword})" if keyword else ""
        title = f"{metric.upper()} by Well - Sorted by {sort_by}{kw_str}"
    
    fig = go.Figure()
    
    colors = ['red' if x < 0 else 'steelblue' for x in df[metric]]
    
    fig.add_trace(go.Bar(
        x=df['entity'],
        y=df[metric],
        text=df[sort_by].round(2),
        textposition='outside',
        hovertemplate='<b>%{x}</b><br>' +
                     f'{metric}: %{{y:.2f}}<br>' +
                     f'{sort_by}: %{{text:,.0f}}<extra></extra>',
        marker=dict(color=colors, opacity=0.7)
    ))
    
    fig.update_layout(
        title=title,
        xaxis_title='Well Name',
        yaxis_title=metric.upper(),
        template='plotly_white',
        showlegend=False,
        xaxis=dict(tickangle=-45),
        yaxis=dict(range=[0, M_y])
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
    
    return fig


def plot_metric_bars_grouped(
    results_df, 
    metric='mape', 
    n_wells=None,
    ascending=False, 
    title=None, 
    save_html=None, 
    M_y=None
):
    """Grouped bar plot of metric values by well and keyword."""
    df = results_df.copy()
    
    df = df.dropna(subset=[metric])
    df = df[df['entity'] != 'FIELD']
    
    if df.empty:
        print(f"No data available for {metric}")
        return
    
    if n_wells:
        top_wells = []
        for kw in df['keyword'].unique():
            df_kw = df[df['keyword'] == kw].sort_values(metric, ascending=ascending).head(n_wells)
            top_wells.extend(df_kw['entity'].unique())
        df = df[df['entity'].isin(top_wells)]
    
    df_pivot = df.pivot(index='entity', columns='keyword', values=metric)
    df_pivot = df_pivot.sort_values(df_pivot.columns[0], ascending=ascending)
    
    if title is None:
        title = f"{metric.upper()} Comparison by Well"
    
    fig = go.Figure()
    
    for col in df_pivot.columns:
        fig.add_trace(go.Bar(
            x=df_pivot.index,
            y=df_pivot[col],
            name=col,
            hovertemplate=f'<b>%{{x}}</b><br>{col}: %{{y:.2f}}<extra></extra>'
        ))
    
    fig.update_layout(
        title=title,
        xaxis_title='Well Name',
        yaxis_title=metric.upper(),
        template='plotly_white',
        barmode='group',
        xaxis=dict(tickangle=-45),
        yaxis=dict(range=[0, M_y])
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
    
    return fig


def show_groups(summary_data):
    """Quick function to show only groups."""
    all_entities = set()
    
    for col in summary_data.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            entity = col[1]
            if entity != 'FIELD' and entity.isupper() and not any(c.isdigit() for c in entity):
                all_entities.add(entity)
    
    groups = sorted(all_entities)
    print(f"Groups found: {groups}")
    return groups


def plot_field_comparison(summary_data, keyword='FOPR', title=None, save_html=None):
    """
    Plot field-level comparison of simulation vs history for a given keyword.
    
    Axis specifications:
    - Y-axis: 0 to (max value × 1.1)
    - X-axis: min date to max date from both datasets
    
    Parameters:
    -----------
    summary_data : DataFrame - Eclipse summary data
    keyword : str - Field keyword (e.g., 'FOPR', 'FOPT', 'FWPR', 'FGPR')
    title : str - Plot title
    save_html : str - Path to save HTML file
    """
    # Find columns for simulation and history
    sim_col = None
    hist_col = None
    
    for col in summary_data.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            kw, entity = col[0], col[1]
            
            if kw == keyword and entity == 'FIELD':
                sim_col = col
            elif kw == keyword + 'H' and entity == 'FIELD':
                hist_col = col
    
    # Check if columns exist
    if sim_col is None:
        print(f"ERROR: Simulation column '{keyword}' for FIELD not found")
        print(f"Available FIELD columns:")
        for col in summary_data.columns:
            if isinstance(col, tuple) and len(col) >= 2 and col[1] == 'FIELD':
                print(f"  {col[0]}: {col}")
        return
    
    if hist_col is None:
        print(f"WARNING: History column '{keyword}H' for FIELD not found")
        print(f"Plotting simulation only")
        hist_vals = None
    else:
        hist_vals = summary_data[hist_col].values
    
    # Get data - handle both DataFrame and Series
    times = summary_data.index
    sim_data = summary_data[sim_col]
    
    # Convert to numpy array if needed
    if isinstance(sim_data, pd.DataFrame):
        sim_vals = sim_data.iloc[:, 0].values
    elif isinstance(sim_data, pd.Series):
        sim_vals = sim_data.values
    else:
        sim_vals = np.array(sim_data)
    
    if hist_vals is not None:
        hist_data = summary_data[hist_col]
        if isinstance(hist_data, pd.DataFrame):
            hist_vals = hist_data.iloc[:, 0].values
        elif isinstance(hist_data, pd.Series):
            hist_vals = hist_data.values
        else:
            hist_vals = np.array(hist_data)
    
    # Get unit from column
    unit = sim_col[3] if len(sim_col) > 3 else ''
    
    # Debug: Print data statistics
    print(f"\nData Statistics for {keyword}:")
    print(f"  Simulation - Min: {sim_vals.min():,.2f}, Max: {sim_vals.max():,.2f}, Mean: {sim_vals.mean():,.2f}")
    if hist_vals is not None:
        print(f"  History    - Min: {hist_vals.min():,.2f}, Max: {hist_vals.max():,.2f}, Mean: {hist_vals.mean():,.2f}")
    print(f"  Time range: {times.min()} to {times.max()}")
    print(f"  Number of points: {len(times)}")
    
    # Calculate axis ranges AS SPECIFIED
    # Y-axis: max from both data, add 10%, min is 0
    if hist_vals is not None:
        y_max_data = max(sim_vals.max(), hist_vals.max())
    else:
        y_max_data = sim_vals.max()
    
    y_min_plot = 0
    y_max_plot = y_max_data * 1.1  # Add 10%
    
    # X-axis: min and max dates from data
    x_min = times.min()
    x_max = times.max()
    
    print(f"  Y-axis range: [{y_min_plot:,.0f}, {y_max_plot:,.0f}]")
    print(f"  X-axis range: [{x_min}, {x_max}]\n")
    
    # Create figure
    fig = go.Figure()
    
    # Add history trace if available
    if hist_vals is not None:
        fig.add_trace(go.Scatter(
            x=times,
            y=hist_vals,
            mode='lines',
            name='History',
            line=dict(color='black', width=3),
            hovertemplate='<b>History</b><br>Date: %{x}<br>Value: %{y:,.0f}<extra></extra>'
        ))
    
    # Add simulation trace
    fig.add_trace(go.Scatter(
        x=times,
        y=sim_vals,
        mode='lines',
        name='Simulation',
        line=dict(color='#1f77b4', width=2.5),
        hovertemplate='<b>Simulation</b><br>Date: %{x}<br>Value: %{y:,.0f}<extra></extra>'
    ))
    
    # Calculate error metrics if history available
    subtitle = ''
    if hist_vals is not None:
        errors = sim_vals - hist_vals
        mae = np.mean(np.abs(errors))
        rmse = np.sqrt(np.mean(errors**2))
        subtitle = f'<sub>MAE: {mae:,.0f} | RMSE: {rmse:,.0f}</sub>'
    
    # Auto-generate title
    if title is None:
        title = f'Field Level: {keyword} Comparison'
        if subtitle:
            title += '<br>' + subtitle
    
    # Update layout with EXACT axis ranges
    fig.update_layout(
        title=title,
        xaxis_title='Date',
        yaxis_title=f'{keyword} ({unit})' if unit else keyword,
        template='plotly_white',
        width=1200,
        height=600,
        hovermode='x unified',
        legend=dict(
            x=0.02,
            y=0.98,
            bgcolor='rgba(255, 255, 255, 0.8)',
            bordercolor='gray',
            borderwidth=1
        ),
        xaxis=dict(
            range=[x_min, x_max],
            showgrid=True,
            gridwidth=1,
            gridcolor='lightgray'
        ),
        yaxis=dict(
            range=[y_min_plot, y_max_plot],
            showgrid=True,
            gridwidth=1,
            gridcolor='lightgray'
        )
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
    
    return fig


def plot_field_comparison_two_cases(
    summary_data_1, summary_data_2, 
    keyword='FOPR',
    entity_1='FIELD',
    entity_2='FIELD',
    case1_name='Case 1', 
    case2_name='Case 2',
    title=None, 
    save_html=None
):
    """
    Plot comparison of two simulation cases vs history with DIFFERENT entities per case.
    """
    sim_col_1 = None
    sim_col_2 = None
    hist_col = None
    
    # Case 1 - use entity_1
    for col in summary_data_1.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            kw, ent = col[0], col[1]
            if kw == keyword and ent == entity_1:
                sim_col_1 = col
            elif kw == keyword + 'H' and ent == entity_1:
                hist_col = col
    
    # Case 2 - use entity_2
    for col in summary_data_2.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            kw, ent = col[0], col[1]
            if kw == keyword and ent == entity_2:
                sim_col_2 = col
    
    # Check if columns exist
    if sim_col_1 is None:
        print(f"ERROR: '{keyword}' for entity '{entity_1}' NOT FOUND in Case 1")
        print(f"\nAvailable entities for '{keyword}' in Case 1:")
        entities = set()
        for col in summary_data_1.columns:
            if isinstance(col, tuple) and len(col) >= 2 and col[0] == keyword:
                entities.add(col[1])
        for e in sorted(entities)[:15]:
            print(f"  - {e}")
        return
    
    if sim_col_2 is None:
        print(f"ERROR: '{keyword}' for entity '{entity_2}' NOT FOUND in Case 2")
        print(f"\nAvailable entities for '{keyword}' in Case 2:")
        entities = set()
        for col in summary_data_2.columns:
            if isinstance(col, tuple) and len(col) >= 2 and col[0] == keyword:
                entities.add(col[1])
        for e in sorted(entities)[:15]:
            print(f"  - {e}")
        return
    
    # Get Case 1 data
    times_1 = summary_data_1.index
    sim_data_1 = summary_data_1[sim_col_1]
    if isinstance(sim_data_1, pd.DataFrame):
        sim_vals_1 = sim_data_1.iloc[:, 0].values
    elif isinstance(sim_data_1, pd.Series):
        sim_vals_1 = sim_data_1.values
    else:
        sim_vals_1 = np.array(sim_data_1)
    
    # Get Case 2 data
    times_2 = summary_data_2.index
    sim_data_2 = summary_data_2[sim_col_2]
    if isinstance(sim_data_2, pd.DataFrame):
        sim_vals_2 = sim_data_2.iloc[:, 0].values
    elif isinstance(sim_data_2, pd.Series):
        sim_vals_2 = sim_data_2.values
    else:
        sim_vals_2 = np.array(sim_data_2)
    
    # Get history data if available
    hist_vals = None
    hist_times = None
    if hist_col is not None:
        hist_data = summary_data_1[hist_col]
        hist_times = times_1
        if isinstance(hist_data, pd.DataFrame):
            hist_vals = hist_data.iloc[:, 0].values
        elif isinstance(hist_data, pd.Series):
            hist_vals = hist_data.values
        else:
            hist_vals = np.array(hist_data)
    
    # Get unit
    unit = sim_col_1[3] if len(sim_col_1) > 3 else ''
    
    # Print statistics
    print(f"\nData Statistics for {keyword}:")
    print(f"  {case1_name:20} ({entity_1:10}) - Min: {sim_vals_1.min():,.2f}, Max: {sim_vals_1.max():,.2f}, Mean: {sim_vals_1.mean():,.2f}")
    print(f"  {case2_name:20} ({entity_2:10}) - Min: {sim_vals_2.min():,.2f}, Max: {sim_vals_2.max():,.2f}, Mean: {sim_vals_2.mean():,.2f}")
    if hist_vals is not None:
        print(f"  {'History':20} ({entity_1:10}) - Min: {hist_vals.min():,.2f}, Max: {hist_vals.max():,.2f}, Mean: {hist_vals.mean():,.2f}")
    
    # Calculate axis ranges
    all_vals = [sim_vals_1.max(), sim_vals_2.max()]
    if hist_vals is not None:
        all_vals.append(hist_vals.max())
    
    y_max_data = max(all_vals)
    y_min_plot = 0
    y_max_plot = y_max_data * 1.1
    
    all_times = [times_1.min(), times_1.max(), times_2.min(), times_2.max()]
    x_min = min(all_times)
    x_max = max(all_times)
    
    print(f"  Y-axis: [0, {y_max_plot:,.0f}]")
    print(f"  X-axis: [{x_min}, {x_max}]\n")
    
    # Create figure
    fig = go.Figure()
    
    # History (black with stars)
    if hist_vals is not None:
        fig.add_trace(go.Scatter(
            x=hist_times, y=hist_vals,
            mode='lines+markers', name='History',
            line=dict(color='black', width=3),
            marker=dict(symbol='star', size=8, color='black'),
            hovertemplate='<b>History</b><br>%{x}<br>%{y:,.0f}<extra></extra>'
        ))
    
    # Case 1 (blue, solid)
    fig.add_trace(go.Scatter(
        x=times_1, y=sim_vals_1,
        mode='lines', name=case1_name,
        line=dict(color='#1f77b4', width=2.5),
        hovertemplate=f'<b>{case1_name}</b><br>%{{x}}<br>%{{y:,.0f}}<extra></extra>'
    ))
    
    # Case 2 (red, dashed)
    fig.add_trace(go.Scatter(
        x=times_2, y=sim_vals_2,
        mode='lines', name=case2_name,
        line=dict(color='#d62728', width=2.5, dash='dash'),
        hovertemplate=f'<b>{case2_name}</b><br>%{{x}}<br>%{{y:,.0f}}<extra></extra>'
    ))
    
    # Calculate MAE for subtitle
    subtitle = ''
    if hist_vals is not None and len(sim_vals_1) == len(hist_vals) and len(sim_vals_2) == len(hist_vals):
        mae_1 = np.mean(np.abs(sim_vals_1 - hist_vals))
        mae_2 = np.mean(np.abs(sim_vals_2 - hist_vals))
        subtitle = f'<sub>{case1_name} MAE: {mae_1:,.0f} | {case2_name} MAE: {mae_2:,.0f}</sub>'
    
    if title is None:
        # Show entities if they differ
        if entity_1 == entity_2:
            entity_str = f" ({entity_1})" if entity_1 != 'FIELD' else ""
        else:
            entity_str = f" ({entity_1} vs {entity_2})"
        title = f'{keyword}{entity_str} - Case Comparison'
        if subtitle:
            title += '<br>' + subtitle
    
    # Layout
    fig.update_layout(
        title=title,
        xaxis_title='Date',
        yaxis_title=f'{keyword} ({unit})' if unit else keyword,
        template='plotly_white',
        width=1200, height=600,
        hovermode='x unified',
        legend=dict(x=0.02, y=0.98, bgcolor='rgba(255,255,255,0.8)', bordercolor='gray', borderwidth=1),
        xaxis=dict(range=[x_min, x_max], showgrid=True, gridwidth=1, gridcolor='lightgray'),
        yaxis=dict(range=[y_min_plot, y_max_plot], showgrid=True, gridwidth=1, gridcolor='lightgray')
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"Saved to {save_html}")
    
    return fig


def list_all_keywords(summary_data, show_sample=True):
    """List all unique keywords available in the Eclipse summary data."""
    keywords_info = {}
    
    for col in summary_data.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            keyword = col[0]
            entity = col[1]
            
            if keyword not in keywords_info:
                keywords_info[keyword] = {
                    'count': 0,
                    'entities': set(),
                    'unit': col[3] if len(col) > 3 else ''
                }
            
            keywords_info[keyword]['count'] += 1
            keywords_info[keyword]['entities'].add(entity)
    
    summary_list = []
    for keyword, info in sorted(keywords_info.items()):
        entities_list = sorted(list(info['entities']))
        
        has_field = 'FIELD' in entities_list
        has_groups = any(e in ['MN', 'WF', 'UG', 'NA'] for e in entities_list)
        num_wells = len([e for e in entities_list if e not in ['FIELD', 'MN', 'WF', 'UG', 'NA']])
        
        entity_summary = []
        if has_field:
            entity_summary.append('FIELD')
        if has_groups:
            entity_summary.append('GROUPS')
        if num_wells > 0:
            entity_summary.append(f'{num_wells} wells')
        
        summary_list.append({
            'Keyword': keyword,
            'Count': info['count'],
            'Unit': info['unit'],
            'Entities': ', '.join(entity_summary),
            'Sample': ', '.join(entities_list[:3]) if show_sample else ''
        })
    
    df_summary = pd.DataFrame(summary_list)
    
    print(f"{'='*80}")
    print(f"ECLIPSE SUMMARY KEYWORDS")
    print(f"{'='*80}")
    print(f"Total unique keywords: {len(keywords_info)}")
    print(f"Total columns: {len(summary_data.columns)}")
    print(f"{'='*80}\n")
    
    print(df_summary.to_string(index=False))
    
    print(f"\n{'='*80}")
    print("KEYWORD CATEGORIES")
    print(f"{'='*80}")
    
    categories = {
        'Production (Oil)': [k for k in keywords_info.keys() if 'OPR' in k or 'OPT' in k],
        'Production (Water)': [k for k in keywords_info.keys() if 'WPR' in k or 'WPT' in k or 'WCT' in k],
        'Production (Gas)': [k for k in keywords_info.keys() if 'GPR' in k or 'GPT' in k or 'GOR' in k],
        'Injection': [k for k in keywords_info.keys() if 'WIR' in k or 'WIT' in k or 'GIR' in k or 'GIT' in k],
        'Pressure': [k for k in keywords_info.keys() if 'BHP' in k or 'THP' in k or 'FPR' in k],
        'History Match': [k for k in keywords_info.keys() if k.endswith('H')],
    }
    
    categorized = set()
    for cat_list in categories.values():
        categorized.update(cat_list)
    
    categories['Other'] = [k for k in keywords_info.keys() if k not in categorized]
    
    for category, kw_list in categories.items():
        if kw_list:
            print(f"\n{category} ({len(kw_list)}):")
            for kw in sorted(kw_list)[:20]:
                print(f"  - {kw}")
            if len(kw_list) > 20:
                print(f"  ... and {len(kw_list) - 20} more")
    
    print(f"\n{'='*80}")
    print("GROUPS IN FILE")
    print(f"{'='*80}")
    
    all_groups = set()
    for col in summary_data.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            entity = col[1]
            if entity not in ['FIELD'] and entity.isupper() and len(entity) <= 10:
                all_groups.add(entity)
    
    groups = sorted([g for g in all_groups if not any(char.isdigit() for char in g) or '-' in g])
    
    if groups:
        print(f"\nFound {len(groups)} groups:")
        for group in groups:
            group_keywords = set()
            for col in summary_data.columns:
                if isinstance(col, tuple) and len(col) >= 2 and col[1] == group:
                    group_keywords.add(col[0])
            print(f"  - {group:15} ({len(group_keywords)} keywords)")
    else:
        print("\nNo groups found in file")
    
    return df_summary

