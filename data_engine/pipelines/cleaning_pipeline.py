"""Data cleaning pipeline for the Railway Data Quality System.

Handles missing value handling, duplicate removal, and invalid date detection.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional, Tuple


def load_dataframe(filepath: str, encoding: str = 'utf-8') -> pd.DataFrame:
    """Load CSV data into a Pandas DataFrame.
    
    Args:
        filepath: Path to the CSV file
        encoding: File encoding
        
    Returns:
        DataFrame with loaded data, or empty DataFrame on error
    """
    try:
        df = pd.read_csv(filepath, encoding=encoding)
        return df
    except Exception as e:
        print(f"Error loading data: {e}")
        return pd.DataFrame()


def handle_missing_values(
    df: pd.DataFrame,
    fill_value: str = 'Unknown',
    columns: Optional[List[str]] = None
) -> pd.DataFrame:
    """Handle missing values in the DataFrame.
    
    Args:
        df: Input DataFrame
        fill_value: Value to use for filling missing data
        columns: Specific columns to fill; if None, fills all columns
        
    Returns:
        DataFrame with missing values handled
    """
    df_filled = df.copy()
    
    if columns is None:
        # Fill all columns
        for col in df_filled.columns:
            if pd.api.types.is_object_dtype(df_filled[col]):
                df_filled[col] = df_filled[col].fillna(fill_value)
            else:
                df_filled[col] = df_filled[col].ffill()
    else:
        # Fill specified columns only
        for col in columns:
            if col in df_filled.columns and pd.api.types.is_object_dtype(df_filled[col]):
                df_filled[col] = df_filled[col].fillna(fill_value)
            elif col in df_filled.columns:
                df_filled[col] = df_filled[col].ffill()
    
    return df_filled


def remove_duplicates(df: pd.DataFrame, keep: str = 'first') -> pd.DataFrame:
    """Remove duplicate rows from the DataFrame.
    
    Args:
        df: Input DataFrame
        keep: Which duplicate to keep ('first', 'last', or False)
        
    Returns:
        DataFrame with duplicates removed
    """
    df_deduped = df.drop_duplicates(keep=keep)
    return df_deduped


def validate_and_mark_dates(
    df: pd.DataFrame,
    date_columns: Optional[List[str]] = None,
    unknown_value: str = 'Unknown'
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Validate date columns and mark invalid dates.
    
    Args:
        df: Input DataFrame
        date_columns: Specific columns to validate as dates
            (if None, attempts to detect date columns)
        unknown_value: Value to use for previously missing dates
        
    Returns:
        Tuple of (validated DataFrame, summary dictionary)
    """
    df_validated = df.copy()
    summary = {
        'date_columns_detected': [],
        'total_invalid_dates': 0,
        'valid_dates': 0,
        'marked_invalid': [],
    }
    
    # Determine date columns if not specified
    if date_columns is None:
        # Try to detect date columns by name
        potential_date_cols = []
        for col in df_validated.columns:
            col_lower = col.lower()
            if any(keyword in col_lower for keyword in
                   ['time', 'date', 'arrival', 'departure', 'schedule']):
                potential_date_cols.append(col)
        date_columns = potential_date_cols
    
    summary['date_columns_detected'] = date_columns
    
    # Validate each date column
    for date_col in date_columns:
        if date_col not in df_validated.columns:
            continue
        
        valid_count = 0
        invalid_count = 0
        marked_indices = []
        
        for idx in df_validated.index:
            value = df_validated.at[idx, date_col]
            
            if pd.isna(value):
                # Already missing, mark with unknown value
                df_validated.at[idx, date_col] = unknown_value
                marked_indices.append(idx)
                invalid_count += 1
            elif isinstance(value, str):
                # Try to parse as date
                try:
                    # Check if it looks like a valid date format
                    pd.to_datetime(value)
                    valid_count += 1
                except (ValueError, TypeError):
                    # Invalid date format, mark it
                    df_validated.at[idx, date_col] = unknown_value
                    marked_indices.append(idx)
                    invalid_count += 1
            else:
                # Non-string value that isn't NaN
                valid_count += 1
        
        summary['total_invalid_dates'] += invalid_count
        summary['valid_dates'] += valid_count
        summary['marked_invalid'].extend(marked_indices)
    
    return df_validated, summary


def clean_dataset(
    df: pd.DataFrame,
    fill_strategy: str = 'replace',
    detect_duplicates: bool = True,
    detect_dates: bool = True,
    unknown_value: str = 'Unknown'
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Complete data cleaning pipeline.
    
    Args:
        df: Input DataFrame
        fill_strategy: Strategy for handling missing values ('replace' or 'forward_fill')
        detect_duplicates: Whether to detect and remove duplicates
        detect_dates: Whether to validate and mark invalid dates
        unknown_value: Value to use for missing/invalid data
        
    Returns:
        Tuple of (cleaned DataFrame, cleaning summary dictionary)
    """
    summary = {
        'original_rows': len(df),
        'removed_duplicates': 0,
        'filled_missing': 0,
        'invalid_dates_marked': 0,
        'final_rows': 0,
    }
    
    cleaned_df = df.copy()
    
    # Step 1: Remove duplicates if enabled
    if detect_duplicates:
        before_rows = len(cleaned_df)
        cleaned_df = remove_duplicates(cleaned_df)
        summary['removed_duplicates'] = before_rows - len(cleaned_df)
    
    # Step 2: Handle missing values
    fill_value = unknown_value if fill_strategy == 'replace' else 'ffill'
    cleaned_df = handle_missing_values(cleaned_df, fill_value=fill_value)
    filled_count = sum(
        cleaned_df[col].isna().sum() 
        for col in cleaned_df.columns 
        if pd.api.types.is_object_dtype(cleaned_df[col])
    )
    summary['filled_missing'] = filled_count
    
    # Step 3: Validate and mark invalid dates if enabled
    if detect_dates:
        cleaned_df, date_summary = validate_and_mark_dates(cleaned_df, date_columns=None, unknown_value=unknown_value)
        summary['invalid_dates_marked'] = date_summary['total_invalid_dates']
    
    # Update final summary
    summary['final_rows'] = len(cleaned_df)
    
    # Combine all summaries
    final_summary = {
        'original_rows': summary['original_rows'],
        'removed_duplicates': summary['removed_duplicates'],
        'filled_missing': summary['filled_missing'],
        'invalid_dates_marked': summary['invalid_dates_marked'],
        'final_rows': summary['final_rows'],
    }
    
    return cleaned_df, final_summary


def run_cleaning_pipeline(
    filepath: str,
    fill_strategy: str = 'replace',
    fill_value: str = 'Unknown',
    detect_duplicates: bool = True,
    detect_dates: bool = True
) -> Dict[str, Any]:
    """Run the complete data cleaning pipeline on a CSV file.
    
    Args:
        filepath: Path to the CSV file
        fill_strategy: Strategy for handling missing values ('replace' or 'forward_fill')
        fill_value: Value to use for filling missing data
        detect_duplicates: Whether to detect and remove duplicates
        detect_dates: Whether to validate and mark invalid dates
        
    Returns:
        Dictionary with pipeline results including cleaned data and summary
    """
    # Load the data (load_dataframe is defined in this module)
    df = load_dataframe(filepath)
    
    if df.empty:
        return {
            'error': 'Could not load dataset or dataset is empty',
            'original_rows': 0,
            'final_rows': 0,
        }
    
    # Run the complete cleaning pipeline
    cleaned_df, summary = clean_dataset(
        df=df,
        fill_strategy=fill_strategy,
        detect_duplicates=detect_duplicates,
        detect_dates=detect_dates,
        unknown_value=fill_value
    )
    
    # Prepare output
    result = {
        'summary': summary,
        'output_filepath': filepath,
        'cleaned_dataframe': cleaned_df.to_dict(orient='records'),
        'cleaned_record_count': len(cleaned_df),
    }
    
    return result


def get_cleaning_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Get a summary of data quality issues in the DataFrame.
    
    Args:
        df: DataFrame to analyze
        
    Returns:
        Dictionary with quality metrics
    """
    if df.empty:
        return {
            'total_rows': 0,
            'total_columns': 0,
            'missing_values': 0,
            'duplicate_rows': 0,
            'completeness_percentage': 0,
        }
    
    total_cells = df.size
    missing_cells = df.isna().sum().sum()
    duplicate_rows = df.duplicated().sum()
    
    completeness = round(((total_cells - missing_cells) / total_cells * 100) if total_cells > 0 else 100, 2)
    
    return {
        'total_rows': len(df),
        'total_columns': len(df.columns),
        'missing_values': int(missing_cells),
        'duplicate_rows': int(duplicate_rows),
        'completeness_percentage': completeness,
    }