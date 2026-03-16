import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
import sys
import io
import tempfile
import os

# Import plot enhancements module
import plot_enhancements as pe

# Import eclipse parser
try:
    import eclipse_parser as ec
except ImportError:
    st.error("Could not import eclipse_parser. Make sure 'eclipse_parser.py' is in the same directory.")
    st.stop()

# Import history match functions
try:
    from history_match_functions_FIXED import (
        compare_history_match,
        extract_well_locations,
        plot_metric_bars,
        plot_well_locations_with_error,
        plot_field_comparison_two_cases,
        show_groups,
        list_all_keywords
    )
except ImportError as e:
    st.error(f"Could not import history match functions: {str(e)}")
    st.error("Make sure 'history_match_functions_FIXED.py' is in the same directory.")
    st.stop()

# Import well closure functions
try:
    from parse_well_closures_FINAL import parse_well_closures, plot_closure_timeline, plot_well_closures_on_map
except ImportError as e:
    st.error(f"Could not import well closure functions: {str(e)}")
    st.error("Make sure 'parse_well_closures_FINAL.py' is in the same directory.")
    st.stop()


def get_keywords_list(summary_data):
    """Extract list of unique keywords from summary data."""
    keywords = set()
    for col in summary_data.columns:
        if isinstance(col, tuple) and len(col) >= 2:
            keyword = col[0]
            keywords.add(keyword)
    return sorted(list(keywords))


def categorize_keywords(keywords):
    """Categorize keywords for easier selection."""
    categories = {
        'Production (Oil)': [],
        'Production (Water)': [],
        'Production (Gas)': [],
        'Injection': [],
        'Pressure': [],
        'Ratios': [],
        'Other': []
    }
    
    for kw in keywords:
        if 'OPR' in kw or 'OPT' in kw:
            categories['Production (Oil)'].append(kw)
        elif 'WPR' in kw or 'WPT' in kw:
            categories['Production (Water)'].append(kw)
        elif 'GPR' in kw or 'GPT' in kw:
            categories['Production (Gas)'].append(kw)
        elif 'WIR' in kw or 'WIT' in kw or 'GIR' in kw or 'GIT' in kw:
            categories['Injection'].append(kw)
        elif 'BHP' in kw or 'THP' in kw or 'FPR' in kw:
            categories['Pressure'].append(kw)
        elif 'WCT' in kw or 'GOR' in kw:
            categories['Ratios'].append(kw)
        else:
            categories['Other'].append(kw)
    
    # Remove empty categories
    return {k: v for k, v in categories.items() if v}


# Page configuration with professional theme
st.set_page_config(
    page_title="Reservoir Simulation Analysis",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Professional Custom CSS
st.markdown("""
<style>
    /* Main theme colors */
    :root {
        --primary-color: #2E86AB;
        --background-color: #F8F9FA;
        --secondary-background-color: #FFFFFF;
        --text-color: #262730;
        --font: 'Source Sans Pro', sans-serif;
    }
    
    /* Main container */
    .main {
        padding-top: 2rem;
        background-color: var(--background-color);
    }
    
    /* Headers */
    h1 {
        color: #2E86AB;
        font-weight: 600;
        padding-bottom: 1rem;
        border-bottom: 3px solid #2E86AB;
    }
    
    h2 {
        color: #1A5276;
        font-weight: 500;
        margin-top: 1.5rem;
    }
    
    h3 {
        color: #34495E;
        font-weight: 500;
    }
    
    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: #E8EEF2;
        padding: 0.5rem;
        border-radius: 8px;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: 3.5rem;
        padding-left: 2rem;
        padding-right: 2rem;
        background-color: transparent;
        border-radius: 6px;
        color: #5D6D7E;
        font-weight: 500;
    }
    
    .stTabs [aria-selected="true"] {
        background-color: #2E86AB;
        color: white;
    }
    
    /* Buttons */
    .stButton>button {
        background-color: #2E86AB;
        color: white;
        border-radius: 6px;
        padding: 0.5rem 2rem;
        font-weight: 500;
        border: none;
        transition: all 0.3s;
    }
    
    .stButton>button:hover {
        background-color: #1A5276;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    
    /* File uploader */
    .stFileUploader {
        background-color: white;
        padding: 1.5rem;
        border-radius: 8px;
        border: 2px dashed #AEB6BF;
    }
    
    /* Info/Success/Warning boxes */
    .stAlert {
        border-radius: 6px;
        border-left: 4px solid;
    }
    
    /* Selectbox and inputs */
    .stSelectbox, .stTextInput {
        background-color: white;
    }
    
    /* Expander */
    .streamlit-expanderHeader {
        background-color: #E8EEF2;
        border-radius: 6px;
        font-weight: 500;
    }
    
    /* Download button */
    .stDownloadButton>button {
        background-color: #27AE60;
        color: white;
        border-radius: 6px;
        padding: 0.5rem 2rem;
        font-weight: 500;
    }
    
    .stDownloadButton>button:hover {
        background-color: #1E8449;
    }
    
    /* Dataframe */
    .dataframe {
        border: 1px solid #dee2e6 !important;
        border-radius: 6px;
    }
    
    /* Metric cards */
    [data-testid="stMetricValue"] {
        font-size: 2rem;
        color: #2E86AB;
    }
</style>
""", unsafe_allow_html=True)

# Title
st.title("Reservoir Simulation History Match & Analysis Tool")
st.markdown("---")

# Initialize session state
if 'case1_loaded' not in st.session_state:
    st.session_state.case1_loaded = False
if 'case2_loaded' not in st.session_state:
    st.session_state.case2_loaded = False
if 'well_locations_loaded' not in st.session_state:
    st.session_state.well_locations_loaded = False
if 'log_loaded' not in st.session_state:
    st.session_state.log_loaded = False
if 'comp_case1_loaded' not in st.session_state:
    st.session_state.comp_case1_loaded = False
if 'comp_case2_loaded' not in st.session_state:
    st.session_state.comp_case2_loaded = False

# Create tabs
tab1, tab2, tab3, tab4 = st.tabs([
    "Single Case Analysis", 
    "Two Case Comparison",
    "Multi-Case Comparison",
    "Well Closure Analysis"
])

# =============================================================================
# TAB 1: SINGLE CASE ANALYSIS
# =============================================================================
with tab1:
    st.header("Single Case History Match Analysis")
    
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("Data Upload")
        
        # Case 1 upload - FILE BROWSER
        st.markdown("**Step 1: Upload Case 1 Files**")
        st.markdown("Upload .UNSMRY and .SMSPEC files from your simulation case")
        
        uploaded_unsmry = st.file_uploader(
            "Upload .UNSMRY file:",
            type=['UNSMRY', 'unsmry'],
            key='unsmry1',
            help="Browse and select the .UNSMRY file from your simulation case"
        )
        
        uploaded_smspec = st.file_uploader(
            "Upload .SMSPEC file:",
            type=['SMSPEC', 'smspec'],
            key='smspec1',
            help="Browse and select the .SMSPEC file from your simulation case"
        )
        
        if st.button("Load Case 1", type="primary"):
            if uploaded_unsmry is not None and uploaded_smspec is not None:
                try:
                    with st.spinner("Loading Case 1..."):
                        # Create temporary directory
                        temp_dir = tempfile.mkdtemp()
                        
                        # Save uploaded files
                        unsmry_path = os.path.join(temp_dir, "CASE.UNSMRY")
                        smspec_path = os.path.join(temp_dir, "CASE.SMSPEC")
                        
                        with open(unsmry_path, 'wb') as f:
                            f.write(uploaded_unsmry.getbuffer())
                        with open(smspec_path, 'wb') as f:
                            f.write(uploaded_smspec.getbuffer())
                        
                        # Load case
                        case_path = os.path.join(temp_dir, "CASE")
                        st.session_state.case1_summary, st.session_state.case1_wells = ec.read_unsmry(case_path)
                        st.session_state.case1_loaded = True
                        st.session_state.temp_dir1 = temp_dir
                        
                    st.success(f"Case 1 loaded successfully! ({len(st.session_state.case1_summary)} timesteps)")
                except Exception as e:
                    st.error(f"Error loading Case 1: {str(e)}")
            else:
                st.warning("Please upload both .UNSMRY and .SMSPEC files")
        
        # Well locations upload
        st.markdown("---")
        st.markdown("**Step 2: Upload Well Heads File (Optional)**")
        
        well_heads_file = st.file_uploader(
            "Upload Well Heads File (.txt):",
            type=['txt'],
            help="Browse and select Petrel well heads file with surface coordinates"
        )
        
        if well_heads_file is not None:
            try:
                # Save to temporary file
                with tempfile.NamedTemporaryFile(delete=False, suffix='.txt', mode='w') as tmp_file:
                    content = well_heads_file.read().decode('utf-8')
                    tmp_file.write(content)
                    tmp_path = tmp_file.name
                
                st.session_state.well_locations = extract_well_locations(tmp_path)
                st.session_state.well_locations_loaded = True
                os.unlink(tmp_path)
                st.success(f"Well locations loaded! ({len(st.session_state.well_locations)} wells)")
            except Exception as e:
                st.error(f"Error loading well locations: {str(e)}")
    
    with col2:
        st.subheader("Data Info")
        
        if st.session_state.case1_loaded:
            st.info(f"""
            **Case 1 Statistics:**
            - Timesteps: {len(st.session_state.case1_summary)}
            - Date Range: {st.session_state.case1_summary.index[0]} to {st.session_state.case1_summary.index[-1]}
            - Columns: {len(st.session_state.case1_summary.columns)}
            """)
            
            if st.checkbox("Show Available Keywords"):
                with st.expander("Keyword List"):
                    buffer = io.StringIO()
                    original_stdout = sys.stdout
                    sys.stdout = buffer
                    list_all_keywords(st.session_state.case1_summary, show_sample=True)
                    sys.stdout = original_stdout
                    st.text(buffer.getvalue())
        
        if st.session_state.well_locations_loaded:
            st.info(f"**Well Locations:** {len(st.session_state.well_locations)} wells loaded")
    
    # Analysis section
    if st.session_state.case1_loaded:
        st.markdown("---")
        st.subheader("History Match Analysis")
        
        # Keyword selection
        keywords_input = st.text_input(
            "Enter keywords to analyze (comma-separated):",
            value="FOPT,WOPT,WWPT,FGPT,WGPT",
            help="e.g., FOPT,WOPT,WWPT,FOPR,WOPR"
        )
        
        if st.button("Run History Match Analysis"):
            try:
                keywords = [k.strip() for k in keywords_input.split(',')]
                with st.spinner("Running analysis..."):
                    results = compare_history_match(st.session_state.case1_summary, keywords)
                    
                    if st.session_state.well_locations_loaded:
                        results = results.merge(
                            st.session_state.well_locations,
                            left_on='entity',
                            right_on='well_name',
                            how='left'
                        )
                    
                    st.session_state.results = results
                    groups = ['FIELD', 'MN', 'WF', 'UG', 'NA']
                    st.session_state.well_results = results[~results['entity'].isin(groups)]
                    st.session_state.analysis_done = True
                
                st.success("Analysis complete!")
                
                # Display results
                st.dataframe(st.session_state.results.head(20), use_container_width=True)
                
                # Download button
                csv = st.session_state.results.to_csv(index=False)
                st.download_button(
                    label="Download Results CSV",
                    data=csv,
                    file_name="history_match_results.csv",
                    mime="text/csv"
                )
            except Exception as e:
                st.error(f"Error in analysis: {str(e)}")
        
        # Plotting section
        if hasattr(st.session_state, 'analysis_done') and st.session_state.analysis_done:
            st.markdown("---")
            st.subheader("Visualization")
            
            plot_type = st.selectbox(
                "Select Plot Type:",
                ["Metric Bars", "Bubble Map (with Well Locations)", "Well Location Error Map"]
            )
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                plot_keyword = st.selectbox(
                    "Select Keyword:",
                    st.session_state.results['keyword'].unique()
                )
            
            with col2:
                metric = st.selectbox(
                    "Select Metric:",
                    ['mae', 'rmse', 'mape', 'final_percent_error']
                )
            
            with col3:
                n_wells = st.number_input(
                    "Number of Wells:",
                    min_value=1,
                    max_value=100,
                    value=46
                )
            
            if plot_type == "Metric Bars":
                M_y = st.number_input("Max Y-axis (optional, 0 = auto):", min_value=0, value=0)
                M_y_val = M_y if M_y > 0 else None
                
                if st.button("Generate Bar Plot"):
                    try:
                        fig = plot_metric_bars(
                            st.session_state.well_results,
                            metric=metric,
                            keyword=plot_keyword,
                            n_wells=n_wells,
                            M_y=M_y_val
                        )
                        st.plotly_chart(fig, use_container_width=True)
                    except Exception as e:
                        st.error(f"Error creating plot: {str(e)}")
            
            elif plot_type == "Bubble Map (with Well Locations)":
                if st.session_state.well_locations_loaded:
                    if st.button("Generate Bubble Map"):
                        try:
                            fig = plot_well_locations_with_error(
                                st.session_state.well_results,
                                metric=metric,
                                keyword=plot_keyword
                            )
                            st.plotly_chart(fig, use_container_width=True)
                        except Exception as e:
                            st.error(f"Error creating plot: {str(e)}")
                else:
                    st.warning("Please upload Well Heads file first for spatial plotting")
            
            elif plot_type == "Well Location Error Map":
                if st.session_state.well_locations_loaded:
                    col1, col2 = st.columns(2)
                    with col1:
                        size_scale = st.slider("Bubble Size Scale:", min_value=10, max_value=100, value=40)
                    with col2:
                        bubble_cap = st.number_input("Bubble Cap (0 = no cap):", min_value=0, value=0)
                    
                    bubble_cap_val = bubble_cap if bubble_cap > 0 else None
                    
                    if st.button("Generate Well Location Error Map"):
                        try:
                            fig = plot_well_locations_with_error(
                                st.session_state.well_results,
                                metric=metric,
                                keyword=plot_keyword,
                                size_scale=size_scale,
                                bubble_cap=bubble_cap_val
                            )
                            st.plotly_chart(fig, use_container_width=True)
                        except Exception as e:
                            st.error(f"Error creating plot: {str(e)}")
                else:
                    st.warning("Please upload Well Heads file first for spatial plotting")

# =============================================================================
# TAB 2: TWO CASE COMPARISON
# =============================================================================
with tab2:
    st.header("Two Case Comparison")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Case 1")
        
        uploaded_unsmry_c1 = st.file_uploader(
            "Upload Case 1 .UNSMRY file:",
            type=['UNSMRY', 'unsmry'],
            key='unsmry_c1',
            help="Browse and select .UNSMRY file for Case 1"
        )
        
        uploaded_smspec_c1 = st.file_uploader(
            "Upload Case 1 .SMSPEC file:",
            type=['SMSPEC', 'smspec'],
            key='smspec_c1',
            help="Browse and select .SMSPEC file for Case 1"
        )
        
        if st.button("Load Case 1", key="load_case1_comp"):
            if uploaded_unsmry_c1 is not None and uploaded_smspec_c1 is not None:
                try:
                    with st.spinner("Loading Case 1..."):
                        temp_dir = tempfile.mkdtemp()
                        
                        unsmry_path = os.path.join(temp_dir, "CASE1.UNSMRY")
                        smspec_path = os.path.join(temp_dir, "CASE1.SMSPEC")
                        
                        with open(unsmry_path, 'wb') as f:
                            f.write(uploaded_unsmry_c1.getbuffer())
                        with open(smspec_path, 'wb') as f:
                            f.write(uploaded_smspec_c1.getbuffer())
                        
                        case_path = os.path.join(temp_dir, "CASE1")
                        st.session_state.comp_case1, _ = ec.read_unsmry(case_path)
                        st.session_state.temp_dir_c1 = temp_dir
                        st.session_state.comp_case1_loaded = True
                        
                        # Extract keywords
                        st.session_state.comp_keywords1 = get_keywords_list(st.session_state.comp_case1)
                        
                    st.success(f"Case 1 loaded! ({len(st.session_state.comp_case1)} timesteps)")
                except Exception as e:
                    st.error(f"Error: {str(e)}")
            else:
                st.warning("Please upload both files")
    
    with col2:
        st.subheader("Case 2")
        
        uploaded_unsmry_c2 = st.file_uploader(
            "Upload Case 2 .UNSMRY file:",
            type=['UNSMRY', 'unsmry'],
            key='unsmry_c2',
            help="Browse and select .UNSMRY file for Case 2"
        )
        
        uploaded_smspec_c2 = st.file_uploader(
            "Upload Case 2 .SMSPEC file:",
            type=['SMSPEC', 'smspec'],
            key='smspec_c2',
            help="Browse and select .SMSPEC file for Case 2"
        )
        
        if st.button("Load Case 2", key="load_case2_comp"):
            if uploaded_unsmry_c2 is not None and uploaded_smspec_c2 is not None:
                try:
                    with st.spinner("Loading Case 2..."):
                        temp_dir = tempfile.mkdtemp()
                        
                        unsmry_path = os.path.join(temp_dir, "CASE2.UNSMRY")
                        smspec_path = os.path.join(temp_dir, "CASE2.SMSPEC")
                        
                        with open(unsmry_path, 'wb') as f:
                            f.write(uploaded_unsmry_c2.getbuffer())
                        with open(smspec_path, 'wb') as f:
                            f.write(uploaded_smspec_c2.getbuffer())
                        
                        case_path = os.path.join(temp_dir, "CASE2")
                        st.session_state.comp_case2, _ = ec.read_unsmry(case_path)
                        st.session_state.temp_dir_c2 = temp_dir
                        st.session_state.comp_case2_loaded = True
                        
                        # Extract keywords
                        st.session_state.comp_keywords2 = get_keywords_list(st.session_state.comp_case2)
                        
                    st.success(f"Case 2 loaded! ({len(st.session_state.comp_case2)} timesteps)")
                except Exception as e:
                    st.error(f"Error: {str(e)}")
            else:
                st.warning("Please upload both files")
    
    if st.session_state.comp_case1_loaded and st.session_state.comp_case2_loaded:
        st.markdown("---")
        st.subheader("Comparison Settings")
        
        # Get common keywords from both cases
        common_keywords = sorted(list(set(st.session_state.comp_keywords1) & set(st.session_state.comp_keywords2)))
        
        if common_keywords:
            # Categorize keywords for easier selection
            categorized = categorize_keywords(common_keywords)
            
            st.markdown("**Select Keyword (grouped by category):**")
            
            # Create two columns for better layout
            col_left, col_right = st.columns(2)
            
            with col_left:
                # Show categories in expandable sections
                selected_keyword = None
                for category, keywords in categorized.items():
                    with st.expander(f"{category} ({len(keywords)} keywords)"):
                        for kw in keywords:
                            if st.button(kw, key=f"kw_{kw}"):
                                st.session_state.selected_keyword = kw
                
                # Also provide a searchable dropdown
                st.markdown("**Or search/select from dropdown:**")
                keyword_comp = st.selectbox(
                    "All Keywords:",
                    common_keywords,
                    key="keyword_comp",
                    index=common_keywords.index(st.session_state.get('selected_keyword', common_keywords[0]))
                        if st.session_state.get('selected_keyword', common_keywords[0]) in common_keywords
                        else 0
                )
            
            with col_right:
                st.markdown("**Selected Keyword:**")
                st.info(f"**{keyword_comp}**")
                
                # Show keyword info
                kw_in_cat = None
                for cat, kws in categorized.items():
                    if keyword_comp in kws:
                        kw_in_cat = cat
                        break
                if kw_in_cat:
                    st.caption(f"Category: {kw_in_cat}")
        else:
            st.error("No common keywords found between the two cases!")
            keyword_comp = None
        
        if keyword_comp:
            st.markdown("---")
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                # Get available groups
                buffer = io.StringIO()
                sys.stdout = buffer
                groups1 = show_groups(st.session_state.comp_case1)
                sys.stdout = sys.__stdout__
                
                entity1 = st.selectbox(
                    "Case 1 Entity:",
                    ['FIELD'] + (groups1 if groups1 else []),
                    key="entity1"
                )
            
            with col2:
                buffer = io.StringIO()
                sys.stdout = buffer
                groups2 = show_groups(st.session_state.comp_case2)
                sys.stdout = sys.__stdout__
                
                entity2 = st.selectbox(
                    "Case 2 Entity:",
                    ['FIELD'] + (groups2 if groups2 else []),
                    key="entity2"
                )
            
            with col3:
                st.markdown("**Case Names:**")
                case1_name = st.text_input("Case 1 Name:", value="Case 1", key="c1name")
                case2_name = st.text_input("Case 2 Name:", value="Case 2", key="c2name")
            
            if st.button("Generate Comparison Plot", type="primary"):
                try:
                    with st.spinner("Creating plot..."):
                        fig = plot_field_comparison_two_cases(
                            st.session_state.comp_case1,
                            st.session_state.comp_case2,
                            keyword=keyword_comp,
                            entity_1=entity1,
                            entity_2=entity2,
                            case1_name=case1_name,
                            case2_name=case2_name
                        )
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)
                except Exception as e:
                    st.error(f"Error creating plot: {str(e)}")

# =============================================================================
# TAB 3: MULTI-CASE COMPARISON
# =============================================================================
with tab3:
    st.header("Multi-Case Comparison")
    st.markdown("Compare multiple simulation cases with flexible base case selection")
    
    # Initialize session state
    if 'multi_all_cases' not in st.session_state:
        st.session_state.multi_all_cases = {}
    if 'multi_loaded' not in st.session_state:
        st.session_state.multi_loaded = False
    if 'case_order' not in st.session_state:
        st.session_state.case_order = []
    
    # Helper functions
    def extract_case_name(filename):
        """Extract case name from filename by removing extensions"""
        name = filename
        for ext in ['.UNSMRY', '.unsmry', '.SMSPEC', '.smspec']:
            name = name.replace(ext, '')
        return name
    
    def filter_keywords_by_level(keywords, level):
        """Filter keywords by level (Field/Group/Wells/Region)"""
        if level == "Field":
            return [kw for kw in keywords if kw.startswith('F')]
        elif level == "Group":
            return [kw for kw in keywords if kw.startswith('G')]
        elif level == "Wells":
            return [kw for kw in keywords if kw.startswith('W')]
        elif level == "Region":
            return [kw for kw in keywords if kw.startswith('R')]
        return keywords
    
    def get_entities_for_level(all_cases, level):
        """Get unique entities across ALL cases for the selected level"""
        entities = set()
        for case_data in all_cases.values():
            for col in case_data.columns:
                if isinstance(col, tuple) and len(col) >= 2:
                    keyword, entity = col[0], col[1]
                    if level == "Field" and keyword.startswith('F'):
                        if entity == 'FIELD':
                            entities.add(entity)
                    elif level == "Group" and keyword.startswith('G'):
                        if entity != 'FIELD' and entity.isupper() and not any(c.isdigit() for c in entity):
                            entities.add(entity)
                    elif level == "Wells" and keyword.startswith('W'):
                        if entity != 'FIELD' and not (entity.isupper() and not any(c.isdigit() for c in entity)):
                            entities.add(entity)
                    elif level == "Region" and keyword.startswith('R'):
                        # For regions, use the num field (col[2]) which contains region number
                        if len(col) >= 3 and col[2] > 0:  # col[2] is the region number
                            entities.add(f"Region {col[2]}")
        return sorted(list(entities))
    
    def get_all_keywords(all_cases, level):
        """Get unique keywords across ALL cases"""
        keywords = set()
        for case_data in all_cases.values():
            for col in case_data.columns:
                if isinstance(col, tuple) and len(col) >= 2:
                    keyword = col[0]
                    if level == "Field" and keyword.startswith('F'):
                        keywords.add(keyword)
                    elif level == "Group" and keyword.startswith('G'):
                        keywords.add(keyword)
                    elif level == "Wells" and keyword.startswith('W'):
                        keywords.add(keyword)
                    elif level == "Region" and keyword.startswith('R'):
                        keywords.add(keyword)
        return sorted(list(keywords))
    
    # Step 1: Upload ALL Cases
    st.subheader("Step 1: Upload All Cases")
    
    st.markdown("**Upload all case files (.UNSMRY + .SMSPEC pairs):**")
    uploaded_files = st.file_uploader(
        "Select all .UNSMRY and .SMSPEC files:",
        type=['UNSMRY', 'unsmry', 'SMSPEC', 'smspec'],
        accept_multiple_files=True,
        key='multi_all_files'
    )
    
    if st.button("Load All Cases", type="primary"):
        if uploaded_files:
            try:
                with st.spinner("Loading cases..."):
                    # Group files by case name
                    case_files = {}
                    for f in uploaded_files:
                        case_name = extract_case_name(f.name)
                        if case_name not in case_files:
                            case_files[case_name] = {'unsmry': None, 'smspec': None}
                        
                        if f.name.upper().endswith(('.UNSMRY')):
                            case_files[case_name]['unsmry'] = f
                        elif f.name.upper().endswith(('.SMSPEC')):
                            case_files[case_name]['smspec'] = f
                    
                    # Load each case
                    st.session_state.multi_all_cases = {}
                    loaded_count = 0
                    
                    for case_name, files in case_files.items():
                        if files['unsmry'] and files['smspec']:
                            temp_dir = tempfile.mkdtemp()
                            
                            unsmry_path = os.path.join(temp_dir, f"{case_name}.UNSMRY")
                            smspec_path = os.path.join(temp_dir, f"{case_name}.SMSPEC")
                            
                            with open(unsmry_path, 'wb') as f:
                                f.write(files['unsmry'].getbuffer())
                            with open(smspec_path, 'wb') as f:
                                f.write(files['smspec'].getbuffer())
                            
                            case_path = os.path.join(temp_dir, case_name)
                            case_data, _ = ec.read_unsmry(case_path)
                            
                            st.session_state.multi_all_cases[case_name] = case_data
                            loaded_count += 1
                    
                    st.session_state.multi_loaded = True
                    st.session_state.case_order = list(st.session_state.multi_all_cases.keys())
                    
                st.success(f"✅ Loaded {loaded_count} cases successfully!")
                
            except Exception as e:
                st.error(f"Error loading cases: {str(e)}")
        else:
            st.warning("Please upload case files first")
    
    if st.session_state.multi_loaded:
        st.info(f"Loaded cases: {', '.join(st.session_state.multi_all_cases.keys())}")
        
        # Step 2: Configure Base Case
        st.markdown("---")
        st.subheader("Step 2: Configure Base Case")
        
        use_base_case = st.checkbox("Use a base case for difference calculations", value=True)
        
        base_case_name = None
        if use_base_case:
            base_case_name = st.selectbox(
                "Select Base Case:",
                options=list(st.session_state.multi_all_cases.keys()),
                help="This case will be used as reference for difference calculations"
            )
            st.info(f"Base case: **{base_case_name}**")
        else:
            st.info("No base case selected - absolute values only")
        
        # Step 3: Reorder Cases
        st.markdown("---")
        st.subheader("Step 3: Reorder Cases for Display")
        
        st.markdown("Drag to reorder (first = leftmost in charts):")
        
        # Manual reordering with up/down buttons
        col1, col2 = st.columns([3, 1])
        
        with col1:
            for idx, case in enumerate(st.session_state.case_order):
                cols = st.columns([4, 1, 1])
                with cols[0]:
                    st.text(f"{idx+1}. {case}")
                with cols[1]:
                    if idx > 0:
                        if st.button("↑", key=f"up_{case}"):
                            st.session_state.case_order[idx], st.session_state.case_order[idx-1] = \
                                st.session_state.case_order[idx-1], st.session_state.case_order[idx]
                            st.rerun()
                with cols[2]:
                    if idx < len(st.session_state.case_order) - 1:
                        if st.button("↓", key=f"down_{case}"):
                            st.session_state.case_order[idx], st.session_state.case_order[idx+1] = \
                                st.session_state.case_order[idx+1], st.session_state.case_order[idx]
                            st.rerun()
        
        # Step 4: Configure Comparison
        st.markdown("---")
        st.subheader("Step 4: Configure Comparison")
        
        level = st.radio("Select Level:", ["Field", "Group", "Wells", "Region"], horizontal=True)
        
        entities = get_entities_for_level(st.session_state.multi_all_cases, level)
        
        if entities:
            st.markdown(f"**Select {level} Entities:**")
            selected_entities = []
            cols = st.columns(3)
            for idx, entity in enumerate(entities):
                with cols[idx % 3]:
                    if st.checkbox(entity, key=f'ent_{entity}'):
                        selected_entities.append(entity)
            
            if selected_entities:
                st.success(f"Selected: {', '.join(selected_entities)}")
                st.info(f"DEBUG: selected_entities = {selected_entities}")
                st.markdown("---")
                
                # Step 5: Select Keywords
                st.subheader("Step 5: Select Keywords")
                
                all_keywords = get_all_keywords(st.session_state.multi_all_cases, level)
                
                # Categorize keywords
                rate_keywords = [kw for kw in all_keywords if kw.endswith('R')]
                total_keywords = [kw for kw in all_keywords if kw.endswith('T')]
                other_keywords = [kw for kw in all_keywords if not (kw.endswith('R') or kw.endswith('T'))]
                
                col1, col2, col3 = st.columns(3)
                
                selected_rate = []
                selected_total = []
                selected_other = []
                
                with col1:
                    if rate_keywords:
                        st.markdown("**Rate Keywords (ending with 'R'):**")
                        for kw in rate_keywords:
                            if st.checkbox(kw, key=f'kw_rate_{kw}'):
                                selected_rate.append(kw)
                
                with col2:
                    if total_keywords:
                        st.markdown("**Total Keywords (ending with 'T'):**")
                        for kw in total_keywords:
                            if st.checkbox(kw, key=f'kw_total_{kw}'):
                                selected_total.append(kw)
                
                with col3:
                    if other_keywords:
                        st.markdown("**Other Keywords:**")
                        for kw in other_keywords:
                            if st.checkbox(kw, key=f'kw_other_{kw}'):
                                selected_other.append(kw)
                
                selected_kw = selected_rate + selected_total + selected_other
                
                st.markdown("---")
                st.subheader("Step 6: Generate Plots")
                
                # Plot type selection (OUTSIDE if selected_kw for Cross Plot)
                plot_options = ["Scatter Line Plots", "Bar Charts (Absolute Values)", "Cross Plot"]
                if use_base_case and base_case_name:
                    plot_options.insert(2, "Bar Charts (Differences vs Base)")
                
                plot_type = st.radio("Plot Type:", plot_options, horizontal=True)
                
                # Cross Plot has its own configuration
                if plot_type != "Cross Plot":
                    # For other plot types, require keywords selection
                    if not selected_kw:
                        st.warning("⚠️ Please select at least one keyword in Step 5 above")
                    else:
                        st.info(f"DEBUG: selected_kw = {selected_kw}")
                        
                        # Standard professional color palette (10 colors)
                        standard_colors = [
                            '#1f77b4',  # Blue
                            '#ff7f0e',  # Orange
                            '#2ca02c',  # Green
                            '#d62728',  # Red
                            '#9467bd',  # Purple
                            '#8c564b',  # Brown
                            '#e377c2',  # Pink
                            '#7f7f7f',  # Gray
                            '#bcbd22',  # Olive
                            '#17becf',  # Cyan
                        ]
                        
                        # Case management section
                        st.markdown("### Plot Settings")
                        
                        col1, col2 = st.columns([2, 1])
                        
                        with col1:
                            st.markdown("**Select Cases to Plot:**")
                            # Use the reordered list
                            ordered_cases = st.session_state.case_order
                            selected_cases = []
                            
                            cols = st.columns(3)
                            for idx, case_name in enumerate(ordered_cases):
                                with cols[idx % 3]:
                                    if st.checkbox(case_name, value=True, key=f'select_{case_name}'):
                                        selected_cases.append(case_name)
                    
                    with col2:
                        if plot_type.startswith("Bar"):
                            bar_width = st.slider("Bar Width:", min_value=0.05, max_value=1.0, value=0.2, step=0.05)
                            st.markdown("**Chart Size:**")
                            chart_width_user = st.slider("Width (pixels):", min_value=400, max_value=2000, value=800, step=100)
                            chart_height_user = st.slider("Height (pixels):", min_value=400, max_value=1200, value=800, step=100)
                        else:
                            # Set defaults for non-bar charts
                            bar_width = 0.2
                            chart_width_user = 800
                            chart_height_user = 800
                    
                    # Color selection for each case
                    case_color_map = {}
                    if selected_cases:
                        with st.expander("🎨 Customize Case Colors"):
                            cols = st.columns(3)
                            for idx, case_name in enumerate(selected_cases):
                                with cols[idx % 3]:
                                    default_color_idx = idx % len(standard_colors)
                                    selected_color = st.selectbox(
                                        f"{case_name}:",
                                        options=range(len(standard_colors)),
                                        format_func=lambda x: ['Blue', 'Orange', 'Green', 'Red', 'Purple', 'Brown', 'Pink', 'Gray', 'Olive', 'Cyan'][x],
                                        index=default_color_idx,
                                        key=f'color_{case_name}'
                                    )
                                    case_color_map[case_name] = standard_colors[selected_color]
                    
                    # Axis customization
                    with st.expander("📊 Customize Axis & Mathematical Operations"):
                        st.markdown("**🧮 Mathematical Operations (Optional):**")
                        st.markdown("Supported: `+`, `-`, `*`, `/`, `^` (power), `log` (base 10), `ln` (natural log)")
                        
                        col1, col2 = st.columns(2)
                        with col1:
                            x_equation = st.text_input(
                                "X-axis Equation:",
                                value="",
                                placeholder="e.g., TIME or FOPT",
                                help="Leave blank to use TIME (date)",
                                key='x_equation'
                            )
                        with col2:
                            y_equation = st.text_input(
                                "Y-axis Equation:",
                                value="",
                                placeholder="e.g., FOPT + WOPT or log(FGPT)",
                                help="Leave blank to use original keyword values",
                                key='y_equation'
                            )
                        
                        st.markdown("---")
                        st.markdown("**Axis Limits (leave blank for auto):**")
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            x_min_input = st.text_input("X-axis Min:", value="", key='x_min')
                        with col2:
                            x_max_input = st.text_input("X-axis Max:", value="", key='x_max')
                        with col3:
                            y_min_input = st.text_input("Y-axis Min:", value="", key='y_min')
                        with col4:
                            y_max_input = st.text_input("Y-axis Max:", value="", key='y_max')
                        
                        # Parse axis limits
                        try:
                            x_axis_min = float(x_min_input) if x_min_input.strip() else None
                        except:
                            x_axis_min = None
                        try:
                            x_axis_max = float(x_max_input) if x_max_input.strip() else None
                        except:
                            x_axis_max = None
                        try:
                            y_axis_min = float(y_min_input) if y_min_input.strip() else None
                        except:
                            y_axis_min = None
                        try:
                            y_axis_max = float(y_max_input) if y_max_input.strip() else None
                        except:
                            y_axis_max = None
                        
                        st.markdown("**Custom Axis Labels:**")
                        col1, col2 = st.columns(2)
                        with col1:
                            custom_x_label = st.text_input("X-axis Label:", value="", placeholder="Leave blank for default")
                        with col2:
                            custom_y_label = st.text_input("Y-axis Label:", value="", placeholder="Leave blank for default")
                    
                    # Case renaming section
                    case_rename_map = {}
                    if selected_cases:
                        with st.expander("✏️ Rename Cases (Optional)"):
                            for case_name in selected_cases:
                                new_name = st.text_input(f"Rename '{case_name}':", value=case_name, key=f'rename_{case_name}')
                                case_rename_map[case_name] = new_name
                    else:
                        for case_name in ordered_cases:
                            case_rename_map[case_name] = case_name
                    
                    # Customize Plot Title section
                    with st.expander("📝 Customize Plot Title (Optional)"):
                        st.markdown("**Default title format:** `{keyword} - {entity}`")
                        st.markdown("Leave blank to use default title")
                        custom_plot_title = st.text_input(
                            "Custom Title:", 
                            value="",
                            placeholder="e.g., Field Oil Production Total",
                            help="Enter your custom title or leave blank for default",
                            key='custom_plot_title'
                        )
                        

                    
                    # Generate button for Scatter/Bar Charts
                    st.markdown("---")
                    if st.button("🎨 Generate Comparison Plots", type="primary", key='generate_multi_plots'):
                        if not selected_cases:
                            st.warning("Please select at least one case to plot")
                        else:
                            try:
                                # Filter and order cases
                                filtered_cases = {k: st.session_state.multi_all_cases[k] for k in selected_cases if k in st.session_state.multi_all_cases}
                                
                                # Reorder according to case_order
                                ordered_filtered = {k: filtered_cases[k] for k in st.session_state.case_order if k in filtered_cases}
                                
                                # Use user-selected colors
                                case_colors = case_color_map
                                
                                if plot_type == "Scatter Line Plots":
                                    # SCATTER LINE PLOTS WITH EQUATIONS AND EXCEL EXPORT
                                    pe.create_scatter_plot_enhanced(
                                        ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
                                        level, x_equation, y_equation, custom_x_label, custom_y_label, custom_plot_title,
                                        x_axis_min, x_axis_max, y_axis_min, y_axis_max, st
                                    )
                                
                                elif plot_type == "Bar Charts (Absolute Values)":
                                    # BAR CHARTS WITH EQUATIONS AND EXCEL EXPORT
                                    pe.create_bar_plot_enhanced(
                                        ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
                                        level, y_equation, custom_y_label, custom_plot_title,
                                        y_axis_min, y_axis_max, bar_width, chart_width_user, chart_height_user, st
                                    )
                                
                                elif plot_type == "Bar Charts (Differences vs Base)":
                                    # BAR CHARTS DIFFERENCES WITH EQUATIONS AND EXCEL EXPORT
                                    pe.create_bar_diff_plot_enhanced(
                                        ordered_filtered, case_rename_map, case_colors, selected_entities, selected_kw,
                                        level, base_case_name, st.session_state.multi_all_cases, y_equation, custom_y_label, custom_plot_title,
                                        y_axis_min, y_axis_max, bar_width, chart_width_user, chart_height_user, st
                                    )
                            
                            except Exception as e:
                                st.error(f"Error: {str(e)}")
                                import traceback
                                st.error(traceback.format_exc())
                
                # CROSS PLOT SECTION
                if plot_type == "Cross Plot":
                    st.markdown("## Cross Plot Configuration")
                    st.markdown("Cross plots show the relationship between two keywords (not vs time)")
                    st.markdown("Configure X and Y axes independently")
                    
                    # Two columns for X and Y configuration
                    col_x, col_y = st.columns(2)
                    
                    # ============ X-AXIS CONFIGURATION ============
                    with col_x:
                        st.markdown("### 🔵 X-Axis Configuration")
                        
                        # Step 1: Select Level for X-axis
                        st.markdown("**Step 1: Select Level**")
                        x_level = st.radio(
                            "Level:",
                            ["Field", "Group", "Wells", "Region"],
                            horizontal=False,
                            key='cross_x_level'
                        )
                        
                        # Step 2: Select Entity for X-axis
                        x_entities_available = get_entities_for_level(st.session_state.multi_all_cases, x_level)
                        
                        x_selected_entity = None
                        if x_entities_available:
                            st.markdown("**Step 2: Select Entity**")
                            x_selected_entity = st.selectbox(
                                "Choose entity:",
                                options=x_entities_available,
                                key='cross_x_entity'
                            )
                        
                        # Step 3: Select Keyword for X-axis
                        if x_selected_entity:
                            st.markdown("**Step 3: Select Keyword**")
                            x_all_keywords = get_all_keywords(st.session_state.multi_all_cases, x_level)
                            x_keyword = st.selectbox(
                                "Choose keyword:",
                                options=x_all_keywords,
                                key='cross_x_keyword'
                            )
                            
                            st.success(f"✓ X-Axis: {x_keyword} @ {x_selected_entity} ({x_level})")
                    
                    # ============ Y-AXIS CONFIGURATION ============
                    with col_y:
                        st.markdown("### 🔴 Y-Axis Configuration")
                        
                        # Step 1: Select Level for Y-axis
                        st.markdown("**Step 1: Select Level**")
                        y_level = st.radio(
                            "Level:",
                            ["Field", "Group", "Wells", "Region"],
                            horizontal=False,
                            key='cross_y_level'
                        )
                        
                        # Step 2: Select Entity for Y-axis
                        y_entities_available = get_entities_for_level(st.session_state.multi_all_cases, y_level)
                        
                        y_selected_entity = None
                        if y_entities_available:
                            st.markdown("**Step 2: Select Entity**")
                            y_selected_entity = st.selectbox(
                                "Choose entity:",
                                options=y_entities_available,
                                key='cross_y_entity'
                            )
                        
                        # Step 3: Select Keyword for Y-axis
                        if y_selected_entity:
                            st.markdown("**Step 3: Select Keyword**")
                            y_all_keywords = get_all_keywords(st.session_state.multi_all_cases, y_level)
                            y_keyword = st.selectbox(
                                "Choose keyword:",
                                options=y_all_keywords,
                                key='cross_y_keyword'
                            )
                            
                            st.success(f"✓ Y-Axis: {y_keyword} @ {y_selected_entity} ({y_level})")
                    
                    # ============ PLOT CUSTOMIZATION ============
                    if x_selected_entity and y_selected_entity and 'x_keyword' in locals() and 'y_keyword' in locals():
                        st.markdown("---")
                        st.markdown("### Plot Settings")
                        
                        # Standard colors
                        standard_colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', 
                                         '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
                        
                        # Case selection
                        st.markdown("**Select Cases to Plot:**")
                        cross_selected_cases = []
                        cols = st.columns(3)
                        for idx, case_name in enumerate(st.session_state.case_order):
                            with cols[idx % 3]:
                                if st.checkbox(case_name, value=True, key=f'cross_select_{case_name}'):
                                    cross_selected_cases.append(case_name)
                        
                        # Color selection for each case
                        cross_case_color_map = {}
                        if cross_selected_cases:
                            with st.expander("🎨 Customize Case Colors"):
                                cols = st.columns(3)
                                for idx, case_name in enumerate(cross_selected_cases):
                                    with cols[idx % 3]:
                                        default_color_idx = idx % len(standard_colors)
                                        selected_color = st.selectbox(
                                            f"{case_name}:",
                                            options=range(len(standard_colors)),
                                            format_func=lambda x: ['Blue', 'Orange', 'Green', 'Red', 'Purple', 'Brown', 'Pink', 'Gray', 'Olive', 'Cyan'][x],
                                            index=default_color_idx,
                                            key=f'cross_color_{case_name}'
                                        )
                                        cross_case_color_map[case_name] = standard_colors[selected_color]
                        
                        # Axis customization
                        with st.expander("📊 Customize Axis"):
                            st.markdown("**Axis Limits (leave blank for auto):**")
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                cross_x_min_input = st.text_input("X-axis Min:", value="", key='cross_x_min')
                            with col2:
                                cross_x_max_input = st.text_input("X-axis Max:", value="", key='cross_x_max')
                            with col3:
                                cross_y_min_input = st.text_input("Y-axis Min:", value="", key='cross_y_min')
                            with col4:
                                cross_y_max_input = st.text_input("Y-axis Max:", value="", key='cross_y_max')
                            
                            # Parse axis limits
                            try:
                                cross_x_axis_min = float(cross_x_min_input) if cross_x_min_input.strip() else None
                            except:
                                cross_x_axis_min = None
                            try:
                                cross_x_axis_max = float(cross_x_max_input) if cross_x_max_input.strip() else None
                            except:
                                cross_x_axis_max = None
                            try:
                                cross_y_axis_min = float(cross_y_min_input) if cross_y_min_input.strip() else None
                            except:
                                cross_y_axis_min = None
                            try:
                                cross_y_axis_max = float(cross_y_max_input) if cross_y_max_input.strip() else None
                            except:
                                cross_y_axis_max = None
                            
                            st.markdown("**Custom Axis Labels:**")
                            col1, col2 = st.columns(2)
                            with col1:
                                cross_custom_x_label = st.text_input("X-axis Label:", value="", placeholder="Leave blank for default", key='cross_custom_x')
                            with col2:
                                cross_custom_y_label = st.text_input("Y-axis Label:", value="", placeholder="Leave blank for default", key='cross_custom_y')
                        
                        # Case renaming section
                        cross_case_rename_map = {}
                        if cross_selected_cases:
                            with st.expander("✏️ Rename Cases (Optional)"):
                                for case_name in cross_selected_cases:
                                    new_name = st.text_input(f"Rename '{case_name}':", value=case_name, key=f'cross_rename_{case_name}')
                                    cross_case_rename_map[case_name] = new_name
                        else:
                            for case_name in st.session_state.case_order:
                                cross_case_rename_map[case_name] = case_name
                        
                        # Customize Plot Title section
                        with st.expander("📝 Customize Plot Title (Optional)"):
                            st.markdown("**Default title format:** `{x_keyword} ({x_entity}) vs {y_keyword} ({y_entity})`")
                            st.markdown("Leave blank to use default title")
                            cross_custom_plot_title = st.text_input(
                                "Custom Title:", 
                                value="",
                                placeholder="e.g., Oil Production vs Water Cut Analysis",
                                help="Enter your custom title or leave blank for default",
                                key='cross_custom_plot_title'
                            )
                        
                        # Generate button
                        st.markdown("---")

                    # Equation inputs for Cross Plot
                    with st.expander("🧮 Mathematical Operations (Optional)"):
                        st.markdown("Apply equations to X and/or Y axes")
                        st.markdown("Examples: `FOPT + WOPT`, `log(FOPT)`, `FOPT / FGPT`")
                        col1, col2 = st.columns(2)
                        with col1:
                            x_equation = st.text_input(
                                "X-axis Equation:",
                                value="",
                                placeholder="e.g., FOPT + WOPT",
                                key='cross_x_equation'
                            )
                        with col2:
                            y_equation_cross = st.text_input(
                                "Y-axis Equation:",
                                value="",
                                placeholder="e.g., log(FGPT)",
                                key='cross_y_equation'
                            )
                    
                    if st.button("📊 Generate Cross Plot", type="primary", key='gen_cross'):
                        if not cross_selected_cases:
                            st.warning("Please select at least one case to plot")
                        else:
                            try:
                                filtered_cases = {k: st.session_state.multi_all_cases[k] for k in cross_selected_cases if k in st.session_state.multi_all_cases}
                                ordered_filtered = {k: filtered_cases[k] for k in st.session_state.case_order if k in filtered_cases}
                                
                                pe.create_cross_plot_enhanced(
                                    ordered_filtered, cross_case_rename_map, cross_case_color_map,
                                    x_level, x_selected_entity, x_keyword,
                                    y_level, y_selected_entity, y_keyword,
                                    x_equation, y_equation_cross,
                                    cross_custom_x_label, cross_custom_y_label, cross_custom_plot_title,
                                    cross_x_axis_min, cross_x_axis_max, cross_y_axis_min, cross_y_axis_max, st
                                )
                            
                            except Exception as e:
                                st.error(f"Error: {str(e)}")
                                import traceback
                                st.error(traceback.format_exc())
                    else:
                        if not (x_selected_entity and y_selected_entity):
                            st.info("👆 Please complete both X and Y axis configurations above")

with tab4:
    st.header("🔧 Well Closure Analysis")
    st.markdown("Analyze well closure events from simulation log files")
    
    log_file = st.file_uploader(
        "Upload Simulation Log File (result.log):",
        type=['log', 'txt'],
        help="Upload the result.log file from your Eclipse/tNavigator simulation"
    )
    
    if log_file is not None:
        try:
            # Save to temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix='.log', mode='wb') as tmp_file:
                tmp_file.write(log_file.read())
                tmp_log_path = tmp_file.name
            
            col1, col2 = st.columns(2)
            
            with col1:
                if st.button("🔍 Parse Well Closures", type="primary"):
                    with st.spinner("Parsing log file..."):
                        # Redirect stdout to capture prints
                        buffer = io.StringIO()
                        sys.stdout = buffer
                        
                        df_closures = parse_well_closures(
                            tmp_log_path,
                            save_excel=None,
                            save_csv=None
                        )
                        
                        output_text = buffer.getvalue()
                        sys.stdout = sys.__stdout__
                        
                        st.session_state.df_closures = df_closures
                        st.session_state.log_loaded = True
                    
                    st.success("✅ Parsing complete!")
                    
                    # Display summary
                    with st.expander("📋 Parsing Summary"):
                        st.text(output_text)
            
            if st.session_state.log_loaded:
                with col2:
                    # Excel download
                    excel_buffer = io.BytesIO()
                    with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                        st.session_state.df_closures[['Well_Name', 'Date', 'Step', 'Reason', 'Actual_Value', 'Limit_Value']].to_excel(
                            writer, sheet_name='Well_Closures', index=False
                        )
                    
                    st.download_button(
                        label="📥 Download Excel Report",
                        data=excel_buffer.getvalue(),
                        file_name="well_closures.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    
                    # CSV download
                    csv_closures = st.session_state.df_closures[['Well_Name', 'Date', 'Step', 'Reason', 'Actual_Value', 'Limit_Value']].to_csv(index=False)
                    st.download_button(
                        label="📥 Download CSV",
                        data=csv_closures,
                        file_name="well_closures.csv",
                        mime="text/csv"
                    )
                
                # Display dataframe
                st.markdown("---")
                st.subheader("📊 Closure Events Table")
                st.dataframe(
                    st.session_state.df_closures[['Well_Name', 'Date', 'Step', 'Reason', 'Actual_Value', 'Limit_Value']],
                    use_container_width=True,
                    height=400
                )
                
                # Timeline plot
                st.markdown("---")
                st.subheader("📈 Closure Timeline")
                
                if st.button("📊 Generate Timeline Plot"):
                    try:
                        with st.spinner("Creating timeline..."):
                            fig = plot_closure_timeline(st.session_state.df_closures)
                            if fig:
                                st.plotly_chart(fig, use_container_width=True)
                    except Exception as e:
                        st.error(f"❌ Error creating timeline: {str(e)}")
                
                # Spatial map
                st.markdown("---")
                st.subheader("🗺️ Spatial Map of Well Closures")
                
                st.markdown("Upload well location data to visualize closure reasons on a map")
                
                well_loc_file = st.file_uploader(
                    "Upload Well Locations (CSV):",
                    type=['csv'],
                    help="CSV with columns: well_name, surface_x, surface_y",
                    key='well_locations_closure'
                )
                
                if well_loc_file is not None:
                    try:
                        well_locations_df = pd.read_csv(well_loc_file)
                        
                        # Validate columns
                        required_cols = ['well_name', 'surface_x', 'surface_y']
                        if all(col in well_locations_df.columns for col in required_cols):
                            st.success(f"✅ Loaded {len(well_locations_df)} well locations")
                            
                            col1, col2 = st.columns([2, 1])
                            
                            with col1:
                                if st.button("🗺️ Generate Spatial Map"):
                                    try:
                                        with st.spinner("Creating spatial map..."):
                                            fig_map = plot_well_closures_on_map(
                                                st.session_state.df_closures,
                                                well_locations_df,
                                                title='Well Closure Reasons - Spatial Map',
                                                marker_size=12
                                            )
                                            if fig_map:
                                                st.plotly_chart(fig_map, use_container_width=True)
                                    except Exception as e:
                                        st.error(f"❌ Error creating map: {str(e)}")
                            
                            with col2:
                                st.markdown("**Legend:**")
                                st.markdown("- 🔴 Red circle: GOR exceeds limit")
                                st.markdown("- 🟦 Teal square: Water cut exceeds limit")
                                st.markdown("- 🟡 Yellow triangle: Oil rate below limit")
                                st.markdown("- ⚪ Hollow circle: No closure")
                        else:
                            st.error(f"❌ CSV must contain columns: {', '.join(required_cols)}")
                    except Exception as e:
                        st.error(f"❌ Error loading well locations: {str(e)}")
            
            # Cleanup
            os.unlink(tmp_log_path)
            
        except Exception as e:
            st.error(f"❌ Error processing log file: {str(e)}")

