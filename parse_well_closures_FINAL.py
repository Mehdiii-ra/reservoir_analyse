import pandas as pd
import re
import plotly.graph_objects as go
import plotly.express as px


def parse_well_closures(log_file_path, save_excel=None, save_csv=None):
    """Parse well closure events from simulation log file."""
    
    print(f"\n{'='*80}")
    print("PARSING WELL CLOSURE EVENTS")
    print(f"{'='*80}\n")
    
    closures = []
    
    with open(log_file_path, 'r') as f:
        for line in f:
            if 'close well' in line.lower():
                try:
                    step_match = re.search(r'step\s+(\d+)', line)
                    step = int(step_match.group(1)) if step_match else None
                    
                    date_match = re.search(r'\(([^)]+)\)', line)
                    if date_match:
                        date_full = date_match.group(1).strip()
                        date_only_match = re.search(r'(\d{1,2}\s+\w{3}\s+\d{4})', date_full)
                        date_str = date_only_match.group(1) if date_only_match else date_full
                    else:
                        date_str = None
                    
                    well_match = re.search(r'close well\s+([A-Za-z0-9_-]+)', line, re.IGNORECASE)
                    well_name = well_match.group(1) if well_match else None
                    
                    reason_match = re.search(r'because\s+(.+?)(?:Workovers|$)', line, re.IGNORECASE)
                    full_reason = reason_match.group(1).strip() if reason_match else None
                    if full_reason and full_reason.endswith('.'):
                        full_reason = full_reason[:-1].strip()
                    
                    reason_category = None
                    actual_value = None
                    limit_value = None
                    
                    if full_reason:
                        if 'gas-oil ratio' in full_reason.lower():
                            reason_category = 'GOR exceeds limit'
                            gor_match = re.search(r'gas-oil ratio\s+([\d.]+)\s+\w+/\w+\s+exceeds the limit\s+([\d.]+)', full_reason, re.IGNORECASE)
                            if gor_match:
                                actual_value = float(gor_match.group(1))
                                limit_value = float(gor_match.group(2))
                        elif 'water cut' in full_reason.lower() and 'exceeds' in full_reason.lower():
                            reason_category = 'Water cut exceeds limit'
                            wct_match = re.search(r'water cut\s+([\d.]+)\s+\w+/\w+\s+exceeds the limit\s+([\d.]+)', full_reason, re.IGNORECASE)
                            if wct_match:
                                actual_value = float(wct_match.group(1))
                                limit_value = float(wct_match.group(2))
                        elif 'oil rate' in full_reason.lower() and 'below' in full_reason.lower():
                            reason_category = 'Oil rate below limit'
                            rate_match = re.search(r'oil rate\s+([\d.]+)\s+\w+/\w+\s+below the limit\s+([\d.]+)', full_reason, re.IGNORECASE)
                            if rate_match:
                                actual_value = float(rate_match.group(1))
                                limit_value = float(rate_match.group(2))
                        else:
                            reason_category = full_reason[:60]
                    
                    closures.append({
                        'Well_Name': well_name,
                        'Date': date_str,
                        'Step': step,
                        'Reason': reason_category,
                        'Actual_Value': actual_value,
                        'Limit_Value': limit_value
                    })
                except:
                    pass
    
    df = pd.DataFrame(closures)
    
    if df.empty:
        print("\n⚠️ No well closure events found")
        return df
    
    df = df.sort_values('Step', ascending=True).reset_index(drop=True)
    
    print(f"\n✓ Found {len(df)} closure events")
    print(f"  Wells: {df['Well_Name'].nunique()}")
    
    if save_excel:
        from openpyxl import load_workbook
        from openpyxl.styles import PatternFill, Font
        
        with pd.ExcelWriter(save_excel, engine='openpyxl') as writer:
            df[['Well_Name', 'Date', 'Step', 'Reason', 'Actual_Value', 'Limit_Value']].to_excel(
                writer, sheet_name='Well_Closures', index=False
            )
        
        wb = load_workbook(save_excel)
        ws = wb['Well_Closures']
        
        color_map = {
            'GOR exceeds limit': 'FFE6E6',
            'Water cut exceeds limit': 'E6F3FF',
            'Oil rate below limit': 'FFF4E6'
        }
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, max_row=len(df)+1), start=2):
            reason = df.iloc[row_idx-2]['Reason']
            fill_color = color_map.get(reason, 'F5F5F5')
            fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type='solid')
            for cell in row:
                cell.fill = fill
        
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        header_font = Font(bold=True, color='FFFFFF')
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        
        wb.save(save_excel)
    
    if save_csv:
        df[['Well_Name', 'Date', 'Step', 'Reason', 'Actual_Value', 'Limit_Value']].to_csv(save_csv, index=False)
    
    return df


def plot_closure_timeline(df, save_html=None):
    """Create interactive timeline plot of well closures."""
    
    if df.empty:
        return None
    
    fig = go.Figure()
    
    reasons = df['Reason'].unique()
    colors = px.colors.qualitative.Plotly
    reason_colors = {reason: colors[i % len(colors)] for i, reason in enumerate(reasons)}
    
    for reason in reasons:
        df_reason = df[df['Reason'] == reason]
        
        fig.add_trace(go.Scatter(
            x=df_reason['Step'],
            y=df_reason['Well_Name'],
            mode='markers',
            name=reason,
            marker=dict(size=10, color=reason_colors[reason], symbol='x', line=dict(width=1.5, color='black')),
            text=df_reason['Date'],
            hovertemplate='<b>%{y}</b><br>Step: %{x}<br>Date: %{text}<br>Reason: ' + reason + '<extra></extra>'
        ))
    
    fig.update_layout(
        title='Well Closure Events Timeline',
        xaxis_title='Simulation Step',
        yaxis_title='Well Name',
        template='plotly_white',
        width=1400,
        height=max(600, 25 * df['Well_Name'].nunique()),
        hovermode='closest'
    )
    
    if save_html:
        fig.write_html(save_html)
    
    return fig


def plot_well_closures_on_map(
    closures_df,
    well_locations_df,
    title=None,
    save_html=None,
    marker_size=12
):
    """
    Plot well closure reasons on a spatial map.
    
    Parameters:
    -----------
    closures_df : DataFrame
        Output from parse_well_closures() with columns: Well_Name, Date, Reason
    well_locations_df : DataFrame  
        Well locations with columns: 'well_name', 'surface_x', 'surface_y'
    title : str, optional
        Plot title
    save_html : str, optional
        Path to save HTML file
    marker_size : int, default=12
        Size of markers for closed wells
    
    Returns:
    --------
    fig : plotly.graph_objects.Figure
        Interactive map figure
    """
    
    if closures_df.empty:
        print("No closure data to plot")
        return None
    
    # Get latest closure reason for each well
    closures_df_sorted = closures_df.sort_values('Step', ascending=True)
    latest_closures = closures_df_sorted.groupby('Well_Name').last().reset_index()
    latest_closures = latest_closures[['Well_Name', 'Reason', 'Date']]
    
    # Merge with well locations
    closed_wells = latest_closures.merge(
        well_locations_df,
        left_on='Well_Name',
        right_on='well_name',
        how='inner'
    )
    
    # Get wells with no closures (for hollow circles)
    all_well_names = set(well_locations_df['well_name'])
    closed_well_names = set(closed_wells['Well_Name'])
    open_well_names = all_well_names - closed_well_names
    
    open_wells = well_locations_df[well_locations_df['well_name'].isin(open_well_names)]
    
    # Define colors and symbols for each closure reason
    reason_styles = {
        'GOR exceeds limit': {'color': '#FF6B6B', 'symbol': 'circle'},           # Red circle
        'Water cut exceeds limit': {'color': '#4ECDC4', 'symbol': 'square'},     # Teal square
        'Oil rate below limit': {'color': '#FFE66D', 'symbol': 'triangle-up'},   # Yellow triangle
        'Gas rate limit': {'color': '#A8E6CF', 'symbol': 'diamond'},             # Green diamond
        'BHP/Pressure limit': {'color': '#C7CEEA', 'symbol': 'star'}             # Purple star
    }
    
    # Create figure
    fig = go.Figure()
    
    # Add wells with no closures (small hollow circles)
    if not open_wells.empty:
        fig.add_trace(go.Scatter(
            x=open_wells['surface_x'],
            y=open_wells['surface_y'],
            mode='markers',
            name='No Closure',
            marker=dict(
                size=8,
                color='rgba(200, 200, 200, 0.3)',  # Light gray, transparent
                symbol='circle-open',
                line=dict(width=1, color='gray')
            ),
            hovertemplate='<b>%{text}</b><br>Status: No Closure<extra></extra>',
            text=open_wells['well_name'],
            showlegend=True
        ))
    
    # Add closed wells - one trace per closure reason
    if not closed_wells.empty:
        unique_reasons = closed_wells['Reason'].unique()
        
        # Assign colors and symbols
        colors_available = px.colors.qualitative.Set2
        symbols_available = ['circle', 'square', 'triangle-up', 'diamond', 'star', 'hexagon', 'cross']
        
        for i, reason in enumerate(unique_reasons):
            df_reason = closed_wells[closed_wells['Reason'] == reason]
            
            # Get color and symbol from predefined or use defaults
            if reason in reason_styles:
                color = reason_styles[reason]['color']
                symbol = reason_styles[reason]['symbol']
            else:
                color = colors_available[i % len(colors_available)]
                symbol = symbols_available[i % len(symbols_available)]
            
            fig.add_trace(go.Scatter(
                x=df_reason['surface_x'],
                y=df_reason['surface_y'],
                mode='markers',
                name=reason,
                marker=dict(
                    size=marker_size,
                    color=color,
                    symbol=symbol,
                    line=dict(width=1.5, color='black')
                ),
                text=df_reason['Well_Name'],
                customdata=df_reason[['Date', 'Reason']],
                hovertemplate='<b>%{text}</b><br>' +
                             'Closure Reason: %{customdata[1]}<br>' +
                             'Date: %{customdata[0]}<extra></extra>',
                showlegend=True
            ))
    
    # Update layout - SAME AS plot_well_locations_with_error
    if title is None:
        title = 'Well Closure Reasons - Spatial Map'
    
    fig.update_layout(
        title=title,
        xaxis_title='X',
        yaxis_title='Y',
        template='plotly_white',
        width=900,
        height=700,
        hovermode='closest',
        legend=dict(
            title='Closure Reason',
            yanchor="top",
            y=0.99,
            xanchor="right",
            x=0.99,
            bgcolor='rgba(255, 255, 255, 0.9)',
            bordercolor='gray',
            borderwidth=1
        )
    )
    
    if save_html:
        fig.write_html(save_html)
        print(f"✓ Saved to: {save_html}")
    
    return fig
