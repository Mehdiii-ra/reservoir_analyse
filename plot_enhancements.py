"""
plot_enhancements.py
====================
Enhanced plotting functions with mathematical operations and Excel export
for reservoir simulation analysis
"""

import pandas as pd
import numpy as np
import plotly.graph_objects as go
import io
import re


def evaluate_equation(equation, case_data, level, entity, is_final_value=False):
    """
    Evaluate mathematical equation using keywords from case data.
    
    Parameters:
    - equation: String like "FOPT + WOPT" or "log(FOPT)"
    - case_data: DataFrame with simulation data
    - level: "Field", "Group", "Wells", or "Region"
    - entity: Entity name (e.g., "FIELD", "BG_PROD")
    - is_final_value: If True, return only final value, else return full time series
    
    Returns:
    - Calculated values (array or float)
    - Unit string
    - Success boolean
    - Error message
    """
    
    if not equation or equation.strip() == "":
        return None, "", False, "Empty equation"
    
    try:
        # Find all keywords in equation (uppercase words)
        keywords_in_eq = re.findall(r'\b[A-Z]{3,}\b', equation)
        
        if not keywords_in_eq:
            return None, "", False, "No valid keywords found in equation"
        
        # Extract data for each keyword
        keyword_data = {}
        unit = ""
        
        for keyword in keywords_in_eq:
            col_found = None
            for col in case_data.columns:
                if isinstance(col, tuple) and len(col) >= 2:
                    if level == "Region":
                        region_num = int(entity.split()[-1]) if "Region" in entity else 0
                        if col[0] == keyword and len(col) >= 3 and col[2] == region_num:
                            col_found = col
                            break
                    else:
                        if col[0] == keyword and col[1] == entity:
                            col_found = col
                            break
            
            if not col_found:
                return None, "", False, f"Keyword '{keyword}' not found for entity '{entity}'"
            
            # Extract values
            sim_data = case_data[col_found]
            if isinstance(sim_data, pd.DataFrame):
                vals = sim_data.iloc[:, 0].values
            elif isinstance(sim_data, pd.Series):
                vals = sim_data.values
            else:
                vals = np.array(sim_data)
            
            # Get unit from first keyword
            if not unit:
                unit = col_found[3] if len(col_found) > 3 else ''
            
            # Store data
            if is_final_value:
                keyword_data[keyword] = float(vals[-1]) if hasattr(vals[-1], '__iter__') else float(vals[-1])
            else:
                keyword_data[keyword] = vals
        
        # Replace keywords in equation with data references
        eval_equation = equation
        for kw in keywords_in_eq:
            eval_equation = eval_equation.replace(kw, f"keyword_data['{kw}']")
        
        # Replace mathematical functions
        eval_equation = eval_equation.replace('^', '**')  # Power
        eval_equation = eval_equation.replace('log(', 'np.log10(')  # log base 10
        eval_equation = eval_equation.replace('ln(', 'np.log(')  # natural log
        
        # Evaluate
        result = eval(eval_equation)
        
        return result, unit, True, ""
        
    except Exception as e:
        return None, "", False, f"Equation error: {str(e)}"


def create_scatter_plot_enhanced(
    ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
    level, x_equation, y_equation, custom_x_label, custom_y_label, custom_plot_title,
    x_axis_min, x_axis_max, y_axis_min, y_axis_max, st
):
    """
    Create scatter line plots with equation support for BOTH X and Y axes and Excel export
    """
    for entity in selected_entities:
        for keyword in selected_kw:
            st.markdown(f"### {entity} - {keyword}")
            
            fig = go.Figure()
            all_vals = []
            all_x_vals = []
            all_times = []
            unit = ''
            x_unit = ''
            
            # Storage for Excel export
            scatter_orig_data = {}
            scatter_calc_data_x = {}
            scatter_calc_data_y = {}
            times_export = None
            
            # Check if equations should be applied
            use_x_equation = x_equation and x_equation.strip()
            use_y_equation = y_equation and y_equation.strip()
            
            for case_name, case_data in ordered_filtered.items():
                display_name = case_rename_map.get(case_name, case_name)
                
                # X-axis data
                if use_x_equation:
                    # Apply X equation
                    x_vals, x_eq_unit, success, error_msg = evaluate_equation(
                        x_equation, case_data, level, entity, is_final_value=False
                    )
                    
                    if not success:
                        st.error(f"⚠️ X-axis equation error for {case_name}: {error_msg}")
                        continue
                    
                    if not x_unit:
                        x_unit = "Calculated"
                    
                    scatter_calc_data_x[case_name] = x_vals
                else:
                    # Use TIME (dates)
                    x_vals = case_data.index
                    if times_export is None:
                        times_export = x_vals
                
                # Y-axis data
                if use_y_equation:
                    # Apply Y equation
                    calc_vals, eq_unit, success, error_msg = evaluate_equation(
                        y_equation, case_data, level, entity, is_final_value=False
                    )
                    
                    if not success:
                        st.error(f"⚠️ Y-axis equation error for {case_name}: {error_msg}")
                        continue
                    
                    sim_vals = calc_vals
                    if not unit:
                        unit = "Calculated"
                    
                    scatter_calc_data_y[case_name] = sim_vals
                else:
                    # Use original keyword
                    col_found = None
                    for col in case_data.columns:
                        if isinstance(col, tuple) and len(col) >= 2:
                            if level == "Region":
                                region_num = int(entity.split()[-1]) if "Region" in entity else 0
                                if col[0] == keyword and len(col) >= 3 and col[2] == region_num:
                                    col_found = col
                                    break
                            else:
                                if col[0] == keyword and col[1] == entity:
                                    col_found = col
                                    break
                    
                    if col_found:
                        if not unit:
                            unit = col_found[3] if len(col_found) > 3 else ''
                        
                        sim_data = case_data[col_found]
                        if isinstance(sim_data, pd.DataFrame):
                            sim_vals = sim_data.iloc[:, 0].values
                        elif isinstance(sim_data, pd.Series):
                            sim_vals = sim_data.values
                        else:
                            sim_vals = np.array(sim_data)
                        
                        scatter_orig_data[case_name] = sim_vals
                    else:
                        continue
                
                all_vals.append(sim_vals.max())
                if use_x_equation:
                    all_x_vals.extend(x_vals)
                else:
                    all_times.extend(x_vals)
                
                fig.add_trace(go.Scatter(
                    x=x_vals,
                    y=sim_vals,
                    mode='lines',
                    name=display_name,
                    line=dict(color=case_colors[case_name], width=2.5),
                    hovertemplate=f'<b>{display_name}</b><br>X: %{{x}}<br>Y: %{{y:,.2f}}<extra></extra>'
                ))
            
            y_max_data = max(all_vals) if all_vals else 1
            y_min_plot = 0
            y_max_plot = y_max_data * 1.1
            
            if use_x_equation:
                x_min = min(all_x_vals) if all_x_vals else 0
                x_max = max(all_x_vals) if all_x_vals else 1
            else:
                x_min = min(all_times) if all_times else None
                x_max = max(all_times) if all_times else None
            
            # Determine axis labels
            if use_x_equation:
                x_label = custom_x_label if custom_x_label else f'{x_equation} ({x_unit})' if x_unit else x_equation
            else:
                x_label = custom_x_label if custom_x_label else 'Date'
            
            if use_y_equation:
                y_label = custom_y_label if custom_y_label else f'{y_equation} ({unit})' if unit else y_equation
            else:
                y_label = custom_y_label if custom_y_label else (f'{keyword} ({unit})' if unit else keyword)
            
            plot_title = custom_plot_title if custom_plot_title else (f'{keyword} ({entity})' if entity != 'FIELD' else keyword)
            
            fig.update_layout(
                title=dict(
                    text=plot_title,
                    font=dict(size=14, color='#2C3E50'),
                    x=0.5,
                    xanchor='center',
                    y=0.98,
                    yanchor='top'
                ),
                xaxis_title=x_label,
                yaxis_title=y_label,
                template='plotly_white',
                width=1200,
                height=600,
                hovermode='x unified',
                legend=dict(
                    x=0.02,
                    y=0.98,
                    bgcolor='rgba(255,255,255,0.8)',
                    bordercolor='gray',
                    borderwidth=1
                ),
                xaxis=dict(
                    range=[x_axis_min if x_axis_min else x_min, x_axis_max if x_axis_max else x_max],
                    showgrid=True,
                    gridwidth=1,
                    gridcolor='lightgray'
                ),
                yaxis=dict(
                    range=[y_axis_min if y_axis_min else y_min_plot, y_axis_max if y_axis_max else y_max_plot],
                    showgrid=True,
                    gridwidth=1,
                    gridcolor='lightgray'
                )
            )
            
            st.plotly_chart(fig, use_container_width=True)
            
            # EXCEL EXPORT
            excel_buffer = io.BytesIO()
            with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                # Original data sheet
                if scatter_orig_data or (not use_y_equation and not use_x_equation):
                    if use_x_equation:
                        # X is equation, Y is original
                        export_data_orig = {}
                        for case_name, case_data in ordered_filtered.items():
                            display_name = case_rename_map.get(case_name, case_name)
                            if case_name in scatter_calc_data_x:
                                export_data_orig[f'{display_name}_X'] = scatter_calc_data_x[case_name]
                            if case_name in scatter_orig_data:
                                export_data_orig[f'{display_name}_Y'] = scatter_orig_data[case_name]
                    else:
                        # X is TIME, Y is original or calculated
                        export_data_orig = {'TIME': times_export}
                        for case_name, case_data in ordered_filtered.items():
                            display_name = case_rename_map.get(case_name, case_name)
                            if case_name in scatter_orig_data:
                                export_data_orig[display_name] = scatter_orig_data[case_name]
                    
                    if len(export_data_orig) > 0:
                        df_export_orig = pd.DataFrame(export_data_orig)
                        df_export_orig.to_excel(writer, sheet_name='Original_Data', index=False)
                
                # Calculated data sheet (if equations used)
                if use_x_equation or use_y_equation:
                    export_data_calc = {}
                    for case_name in ordered_filtered.keys():
                        display_name = case_rename_map.get(case_name, case_name)
                        if case_name in scatter_calc_data_x:
                            export_data_calc[f'{display_name}_X_calc'] = scatter_calc_data_x[case_name]
                        if case_name in scatter_calc_data_y:
                            export_data_calc[f'{display_name}_Y_calc'] = scatter_calc_data_y[case_name]
                    
                    if len(export_data_calc) > 0:
                        df_export_calc = pd.DataFrame(export_data_calc)
                        df_export_calc.to_excel(writer, sheet_name='Calculated_Data', index=False)
            
            st.download_button(
                label=f"📥 Download Excel: {keyword} - {entity}",
                data=excel_buffer.getvalue(),
                file_name=f"scatter_{keyword}_{entity}_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f'download_scatter_{keyword}_{entity}'
            )


def create_bar_plot_enhanced(
    ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
    level, y_equation, custom_y_label, custom_plot_title,
    y_axis_min, y_axis_max, bar_width, chart_width_user, chart_height_user, st
):
    """
    Create bar charts (absolute values) with equation support and Excel export
    """
    total_selected = [kw for kw in selected_kw if kw.endswith('T')]
    if not total_selected:
        st.warning("Bar charts only for Total keywords (ending with 'T')")
    else:
        for entity in selected_entities:
            for keyword in total_selected:
                st.markdown(f"### {entity} - {keyword} (Absolute Values)")
                
                case_names_display = []
                finals = []
                finals_orig = []
                bar_colors_list = []
                unit = ''
                
                # Check if equation should be applied
                use_equation = y_equation and y_equation.strip()
                
                for case_name, case_data in ordered_filtered.items():
                    display_name = case_rename_map.get(case_name, case_name)
                    
                    if use_equation:
                        # Apply equation to get final value
                        calc_val, eq_unit, success, error_msg = evaluate_equation(
                            y_equation, case_data, level, entity, is_final_value=True
                        )
                        
                        if not success:
                            st.error(f"⚠️ Equation error for {case_name}: {error_msg}")
                            continue
                        
                        val = calc_val
                        if not unit:
                            unit = "Calculated"
                    else:
                        # Use original keyword
                        col_found = None
                        for col in case_data.columns:
                            if isinstance(col, tuple) and len(col) >= 2:
                                if level == "Region":
                                    region_num = int(entity.split()[-1]) if "Region" in entity else 0
                                    if col[0] == keyword and len(col) >= 3 and col[2] == region_num:
                                        col_found = col
                                        break
                                else:
                                    if col[0] == keyword and col[1] == entity:
                                        col_found = col
                                        break
                        
                        if col_found:
                            if not unit:
                                unit = col_found[3] if len(col_found) > 3 else ''
                            
                            vals = case_data[col_found].values
                            if isinstance(vals, pd.DataFrame):
                                vals = vals.iloc[:, 0].values
                            val = float(vals[-1]) if hasattr(vals[-1], '__iter__') else float(vals[-1])
                            finals_orig.append(val)
                        else:
                            continue
                    
                    case_names_display.append(display_name)
                    finals.append(val)
                    bar_colors_list.append(case_colors[case_name])
                
                if finals:
                    fig = go.Figure()
                    fig.add_trace(go.Bar(
                        x=case_names_display, y=finals,
                        marker=dict(color=bar_colors_list, line=dict(color='rgba(0,0,0,0.8)', width=1)),
                        width=bar_width,
                        text=[f'{float(v):.2e}' for v in finals],
                        textposition='outside',
                        textfont=dict(size=10, color='black', family='Arial Black'),
                        hovertemplate='<b>%{x}</b><br>Value: %{y:,.2f}<extra></extra>'
                    ))
                    
                    y_label = custom_y_label if custom_y_label else (f'{keyword} ({unit})' if unit else keyword)
                    plot_title = custom_plot_title if custom_plot_title else keyword
                    
                    fig.update_layout(
                        title=dict(
                            text=plot_title,
                            font=dict(size=14, color='#2C3E50'),
                            x=0.5,
                            xanchor='center',
                            y=0.98,
                            yanchor='top'
                        ),
                        xaxis_title='', yaxis_title=y_label,
                        template='plotly_white',
                        width=chart_width_user, height=chart_height_user,
                        showlegend=False,
                        yaxis=dict(range=[y_axis_min, y_axis_max] if y_axis_min or y_axis_max else [0, max(finals)*1.25]),
                        bargap=0.05
                    )
                    fig.update_xaxes(title_font=dict(size=14, color='black'))
                    fig.update_yaxes(title_font=dict(size=16, color='black', family='Arial Black'))
                    fig.update_xaxes(tickfont=dict(size=10, color='black'))
                    st.plotly_chart(fig, use_container_width=False)
                    
                    # EXCEL EXPORT
                    excel_buffer = io.BytesIO()
                    with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                        # Original data
                        if finals_orig or not use_equation:
                            df_export_orig = pd.DataFrame({
                                'Case': case_names_display,
                                'Final Value': finals_orig if finals_orig else finals,
                                'Unit': [unit] * len(case_names_display)
                            })
                            df_export_orig.to_excel(writer, sheet_name='Original_Data', index=False)
                        
                        # Calculated data
                        if use_equation:
                            df_export_calc = pd.DataFrame({
                                'Case': case_names_display,
                                'Calculated Value': finals,
                                'Equation': [y_equation] * len(case_names_display),
                                'Unit': [unit] * len(case_names_display)
                            })
                            df_export_calc.to_excel(writer, sheet_name='Calculated_Data', index=False)
                    
                    st.download_button(
                        label=f"📥 Download Excel: {keyword} - {entity}",
                        data=excel_buffer.getvalue(),
                        file_name=f"bar_absolute_{keyword}_{entity}_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f'download_bar_abs_{keyword}_{entity}'
                    )


def create_bar_diff_plot_enhanced(
    ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
    level, base_case_name, multi_all_cases, y_equation, custom_y_label, custom_plot_title,
    y_axis_min, y_axis_max, bar_width, chart_width_user, chart_height_user, st
):
    """
    Create bar charts (differences vs base) with equation support and Excel export
    """
    total_selected = [kw for kw in selected_kw if kw.endswith('T')]
    if not total_selected:
        st.warning("Bar charts only for Total keywords (ending with 'T')")
    else:
        for entity in selected_entities:
            for keyword in total_selected:
                st.markdown(f"### {entity} - {keyword} (Differences vs {base_case_name})")
                
                # Get base case value
                use_equation = y_equation and y_equation.strip()
                
                if use_equation:
                    # Apply equation to base case
                    base_data = multi_all_cases[base_case_name]
                    base_val, eq_unit, success, error_msg = evaluate_equation(
                        y_equation, base_data, level, entity, is_final_value=True
                    )
                    
                    if not success:
                        st.error(f"⚠️ Equation error for base case: {error_msg}")
                        continue
                    
                    unit = "Calculated"
                else:
                    # Use original keyword
                    base_data = multi_all_cases[base_case_name]
                    base_col = None
                    for col in base_data.columns:
                        if isinstance(col, tuple) and len(col) >= 2:
                            if level == "Region":
                                region_num = int(entity.split()[-1]) if "Region" in entity else 0
                                if col[0] == keyword and len(col) >= 3 and col[2] == region_num:
                                    base_col = col
                                    break
                            else:
                                if col[0] == keyword and col[1] == entity:
                                    base_col = col
                                    break
                    
                    if not base_col:
                        st.error(f"Keyword {keyword} not found for base case {base_case_name}")
                        continue
                    
                    base_vals = base_data[base_col].values
                    if isinstance(base_vals, pd.DataFrame):
                        base_vals = base_vals.iloc[:, 0].values
                    base_val = float(base_vals[-1]) if hasattr(base_vals[-1], '__iter__') else float(base_vals[-1])
                    unit = base_col[3] if len(base_col) > 3 else ''
                
                case_names_display = []
                differences = []
                percentages = []
                bar_colors_list = []
                
                for case_name, case_data in ordered_filtered.items():
                    if case_name == base_case_name:
                        continue
                    
                    display_name = case_rename_map.get(case_name, case_name)
                    
                    if use_equation:
                        val, eq_unit, success, error_msg = evaluate_equation(
                            y_equation, case_data, level, entity, is_final_value=True
                        )
                        
                        if not success:
                            st.error(f"⚠️ Equation error for {case_name}: {error_msg}")
                            continue
                    else:
                        col_found = None
                        for col in case_data.columns:
                            if isinstance(col, tuple) and len(col) >= 2:
                                if level == "Region":
                                    region_num = int(entity.split()[-1]) if "Region" in entity else 0
                                    if col[0] == keyword and len(col) >= 3 and col[2] == region_num:
                                        col_found = col
                                        break
                                else:
                                    if col[0] == keyword and col[1] == entity:
                                        col_found = col
                                        break
                        
                        if col_found:
                            vals = case_data[col_found].values
                            if isinstance(vals, pd.DataFrame):
                                vals = vals.iloc[:, 0].values
                            val = float(vals[-1]) if hasattr(vals[-1], '__iter__') else float(vals[-1])
                        else:
                            continue
                    
                    diff = float(val - base_val)
                    pct = float((diff / base_val * 100)) if base_val != 0 else 0.0
                    
                    case_names_display.append(display_name)
                    differences.append(diff)
                    percentages.append(pct)
                    bar_colors_list.append(case_colors[case_name])
                
                if differences:
                    max_diff = max(differences)
                    min_diff = min(differences)
                    abs_max = max(abs(max_diff), abs(min_diff))
                    y_range_calc = [-abs_max * 1.2, abs_max * 1.2]
                    
                    fig = go.Figure()
                    fig.add_trace(go.Bar(
                        x=case_names_display, y=differences,
                        marker=dict(color=bar_colors_list, line=dict(color='rgba(0,0,0,0.8)', width=1)),
                        width=bar_width,
                        text=[f'{float(d):.2e}' for d in differences],
                        textposition='outside',
                        hovertemplate='<b>%{x}</b><br>Difference: %{y:,.2f}<extra></extra>',
                        textfont=dict(size=10, color='black', family='Arial Black')
                    ))
                    
                    # Percentage annotations
                    annotations = []
                    for i, (name, diff, pct) in enumerate(zip(case_names_display, differences, percentages)):
                        pct_color = '#27AE60' if pct >= 0 else '#E74C3C'
                        annotations.append(dict(
                            x=i, y=diff,
                            text=f'{pct:+.1f}%',
                            showarrow=False,
                            yanchor='bottom' if diff > 0 else 'top',
                            yshift=30 if diff > 0 else -30,
                            font=dict(size=12, family="Arial Black", color=pct_color)
                        ))
                    
                    y_label = custom_y_label if custom_y_label else (f'Difference ({unit})' if unit else 'Difference')
                    y_range_final = [y_axis_min, y_axis_max] if y_axis_min or y_axis_max else y_range_calc
                    plot_title = custom_plot_title if custom_plot_title else f'{keyword} (Δ vs {base_case_name})'
                    
                    fig.update_layout(
                        title=dict(
                            text=plot_title,
                            font=dict(size=14),
                            x=0.5,
                            xanchor='center',
                            y=0.98,
                            yanchor='top'
                        ),
                        xaxis_title='', yaxis_title=y_label,
                        template='plotly_white',
                        width=chart_width_user, height=chart_height_user,
                        showlegend=False,
                        annotations=annotations,
                        yaxis=dict(range=y_range_final, zeroline=True, zerolinewidth=2, zerolinecolor='rgba(52, 73, 94, 0.5)'),
                        bargap=0.05
                    )
                    fig.update_xaxes(title_font=dict(size=14, color='black'))
                    fig.update_yaxes(title_font=dict(size=14, color='black', family='Arial Black'))
                    fig.update_xaxes(tickfont=dict(size=10, color='black'))
                    st.plotly_chart(fig, use_container_width=False)
                    
                    # EXCEL EXPORT
                    excel_buffer = io.BytesIO()
                    with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                        df_export = pd.DataFrame({
                            'Case': case_names_display,
                            'Difference': differences,
                            'Percentage (%)': percentages,
                            'Base Case': [base_case_name] * len(case_names_display),
                            'Base Value': [base_val] * len(case_names_display),
                            'Unit': [unit] * len(case_names_display)
                        })
                        if use_equation:
                            df_export['Equation'] = y_equation
                        df_export.to_excel(writer, sheet_name='Differences', index=False)
                    
                    st.download_button(
                        label=f"📥 Download Excel: {keyword} - {entity} (Differences)",
                        data=excel_buffer.getvalue(),
                        file_name=f"bar_differences_{keyword}_{entity}_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f'download_bar_diff_{keyword}_{entity}'
                    )


def create_cross_plot_enhanced(
    ordered_filtered, cross_case_rename_map, cross_case_color_map,
    x_level, x_selected_entity, x_keyword,
    y_level, y_selected_entity, y_keyword,
    x_equation, y_equation,
    cross_custom_x_label, cross_custom_y_label, cross_custom_plot_title,
    cross_x_axis_min, cross_x_axis_max, cross_y_axis_min, cross_y_axis_max, st
):
    """
    Create cross plot with equation support for both axes and Excel export
    """
    default_title = f'{x_keyword} ({x_selected_entity}) vs {y_keyword} ({y_selected_entity})'
    plot_title = cross_custom_plot_title if cross_custom_plot_title else default_title
    
    st.markdown(f"### {plot_title}")
    
    fig = go.Figure()
    x_unit = ''
    y_unit = ''
    
    # Storage for Excel export
    cross_data_export = {}
    
    use_x_equation = x_equation and x_equation.strip()
    use_y_equation = y_equation and y_equation.strip()
    
    for case_name, case_data in ordered_filtered.items():
        display_name = cross_case_rename_map.get(case_name, case_name)
        
        # X-axis data
        if use_x_equation:
            x_vals, x_eq_unit, success, error_msg = evaluate_equation(
                x_equation, case_data, x_level, x_selected_entity, is_final_value=False
            )
            if not success:
                st.error(f"⚠️ X-axis equation error for {case_name}: {error_msg}")
                continue
            if not x_unit:
                x_unit = "Calculated"
        else:
            # Original X keyword
            x_col_found = None
            for col in case_data.columns:
                if isinstance(col, tuple) and len(col) >= 2:
                    if x_level == "Region":
                        region_num = int(x_selected_entity.split()[-1]) if "Region" in x_selected_entity else 0
                        if col[0] == x_keyword and len(col) >= 3 and col[2] == region_num:
                            x_col_found = col
                            break
                    else:
                        if col[0] == x_keyword and col[1] == x_selected_entity:
                            x_col_found = col
                            break
            
            if not x_col_found:
                continue
            
            if not x_unit:
                x_unit = x_col_found[3] if len(x_col_found) > 3 else ''
            
            x_data = case_data[x_col_found]
            if isinstance(x_data, pd.DataFrame):
                x_vals = x_data.iloc[:, 0].values
            elif isinstance(x_data, pd.Series):
                x_vals = x_data.values
            else:
                x_vals = np.array(x_data)
        
        # Y-axis data
        if use_y_equation:
            y_vals, y_eq_unit, success, error_msg = evaluate_equation(
                y_equation, case_data, y_level, y_selected_entity, is_final_value=False
            )
            if not success:
                st.error(f"⚠️ Y-axis equation error for {case_name}: {error_msg}")
                continue
            if not y_unit:
                y_unit = "Calculated"
        else:
            # Original Y keyword
            y_col_found = None
            for col in case_data.columns:
                if isinstance(col, tuple) and len(col) >= 2:
                    if y_level == "Region":
                        region_num = int(y_selected_entity.split()[-1]) if "Region" in y_selected_entity else 0
                        if col[0] == y_keyword and len(col) >= 3 and col[2] == region_num:
                            y_col_found = col
                            break
                    else:
                        if col[0] == y_keyword and col[1] == y_selected_entity:
                            y_col_found = col
                            break
            
            if not y_col_found:
                continue
            
            if not y_unit:
                y_unit = y_col_found[3] if len(y_col_found) > 3 else ''
            
            y_data = case_data[y_col_found]
            if isinstance(y_data, pd.DataFrame):
                y_vals = y_data.iloc[:, 0].values
            elif isinstance(y_data, pd.Series):
                y_vals = y_data.values
            else:
                y_vals = np.array(y_data)
        
        # Store for Excel export
        cross_data_export[case_name] = {
            'x_vals': x_vals,
            'y_vals': y_vals
        }
        
        fig.add_trace(go.Scatter(
            x=x_vals,
            y=y_vals,
            mode='markers',
            name=display_name,
            marker=dict(
                color=cross_case_color_map[case_name],
                size=8,
                line=dict(width=1, color='black')
            ),
            hovertemplate=f'<b>{display_name}</b><br>X: %{{x:,.2f}}<br>Y: %{{y:,.2f}}<extra></extra>'
        ))
    
    # Determine axis labels
    if use_x_equation:
        x_label = cross_custom_x_label if cross_custom_x_label else f'{x_equation} ({x_unit})' if x_unit else x_equation
    else:
        x_label = cross_custom_x_label if cross_custom_x_label else (f'{x_keyword} ({x_unit})' if x_unit else x_keyword)
    
    if use_y_equation:
        y_label = cross_custom_y_label if cross_custom_y_label else f'{y_equation} ({y_unit})' if y_unit else y_equation
    else:
        y_label = cross_custom_y_label if cross_custom_y_label else (f'{y_keyword} ({y_unit})' if y_unit else y_keyword)
    
    fig.update_layout(
        title=dict(
            text=plot_title,
            font=dict(size=14),
            x=0.5,
            xanchor='center',
            y=0.98,
            yanchor='top'
        ),
        xaxis_title=x_label,
        yaxis_title=y_label,
        template='plotly_white',
        width=800,
        height=800,
        hovermode='closest',
        legend=dict(
            x=0.02,
            y=0.98,
            bgcolor='rgba(255,255,255,0.8)',
            bordercolor='black',
            borderwidth=1
        ),
        xaxis=dict(
            range=[cross_x_axis_min, cross_x_axis_max] if cross_x_axis_min or cross_x_axis_max else None,
            showgrid=True,
            gridwidth=1,
            gridcolor='lightgray'
        ),
        yaxis=dict(
            range=[cross_y_axis_min, cross_y_axis_max] if cross_y_axis_min or cross_y_axis_max else None,
            showgrid=True,
            gridwidth=1,
            gridcolor='lightgray'
        )
    )
    fig.update_xaxes(title_font=dict(size=16, color='black', family='Arial Black'))
    fig.update_yaxes(title_font=dict(size=16, color='black', family='Arial Black'))
    fig.update_layout(font=dict(color='black'))
    fig.update_layout(legend=dict(bordercolor='black'))
    fig.update_xaxes(showline=True, linewidth=1)
    fig.update_yaxes(showline=True, linewidth=1)
    
    st.plotly_chart(fig, use_container_width=True)
    
    # EXCEL EXPORT
    if cross_data_export:
        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            for case_name, data in cross_data_export.items():
                display_name = cross_case_rename_map.get(case_name, case_name)
                df_case = pd.DataFrame({
                    f'X: {x_equation if use_x_equation else x_keyword}': data['x_vals'],
                    f'Y: {y_equation if use_y_equation else y_keyword}': data['y_vals']
                })
                sheet_name = display_name[:31]
                df_case.to_excel(writer, sheet_name=sheet_name, index=False)
        
        st.download_button(
            label=f"📥 Download Cross Plot Data",
            data=excel_buffer.getvalue(),
            file_name=f"crossplot_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key='download_crossplot'
        )
