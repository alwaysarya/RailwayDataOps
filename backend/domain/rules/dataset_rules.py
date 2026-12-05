"""Dataset validation rules for the Railway Data Quality System."""

from typing import Dict, Any, List, Optional, Set
from datetime import datetime

from ...core.exceptions import ValidationException


# Required columns for railway datasets
REQUIRED_RAILWAY_COLUMNS: Set[str] = {
    'train_id',
    'train_name',
    'station',
    'arrival_time',
    'departure_time',
    'platform',
    'delay_minutes',
    'passengers',
    'status',
}

# Optional columns that may appear in railway datasets
OPTIONAL_RAILWAY_COLUMNS: Set[str] = {
    'coach_class',
    'carriage_number',
    'cargo_type',
}

# Valid status values for railway records
VALID_STATUSES: Set[str] = {'on_time', 'delayed', 'cancelled', 'early'}

# Valid platform values (typically platform numbers)
VALID_PLATFORMS: Set[int] = set(range(1, 21))  # Platforms 1-20


def validate_dataset_structure(
    data: Dict[str, Any],
    required_columns: Optional[List[str]] = None,
) -> List[ValidationException]:
    """Validate dataset structure and return list of errors.
    
    Args:
        data: Dataset dictionary containing at least 'filename' and 'headers'
        required_columns: Specific required columns to check
        
    Returns:
        List of ValidationException objects describing structural errors
    """
    errors: List[ValidationException] = []
    
    # Check if data is empty or None
    if not data:
        errors.append(ValidationException(
            message='Dataset data is empty or None',
            field='data',
        ))
        return errors
    
    # Check for required columns
    columns_to_check = set(required_columns) if required_columns else REQUIRED_RAILWAY_COLUMNS
    data_columns: Set[str] = set(data.keys()) if isinstance(data, dict) else set()
    
    missing_columns = columns_to_check - data_columns
    if missing_columns:
        errors.append(ValidationException(
            message=f'Missing required columns: {", ".join(sorted(missing_columns))}',
            field='structure',
            missing_columns=sorted(missing_columns),
        ))
    
    # Check for invalid column names
    invalid_cols = data_columns - REQUIRED_RAILWAY_COLUMNS - OPTIONAL_RAILWAY_COLUMNS
    if invalid_cols:
        errors.append(ValidationException(
            message=f'Unexpected columns found: {", ".join(sorted(invalid_cols))}',
            field='structure',
            unexpected_columns=sorted(invalid_cols),
        ))
    
    return errors


def validate_required_fields(
    row: Dict[str, Any],
    required: Set[str],
) -> List[ValidationException]:
    """Validate that required fields are present and non-empty in a row.
    
    Args:
        row: Dictionary representing a single data row
        required: Set of field names that must be present and non-empty
        
    Returns:
        List of ValidationException objects
    """
    errors: List[ValidationException] = []
    
    for field in required:
        value = row.get(field)
        if value is None:
            errors.append(ValidationException(
                message=f'Required field "{field}" is missing',
                field=field,
            ))
        elif isinstance(value, str) and value.strip() == '':
            errors.append(ValidationException(
                message=f'Required field "{field}" is empty',
                field=field,
            ))
    
    return errors


def validate_date_format(
    value: Any,
    field_name: str,
) -> Optional[ValidationException]:
    """Validate that a value is a valid date/time format.
    
    Args:
        value: The date/time value to validate
        field_name: Name of the field being validated
        
    Returns:
        ValidationException if invalid, None if valid
    """
    if value is None or value == '' or value == 'Unknown':
        # Empty/unknown values are acceptable (will be handled as missing)
        return None
    
    value_str = str(value).strip()
    
    # Common railway time formats
    date_formats = [
        '%Y-%m-%d %H:%M',      # 2024-01-15 08:30
        '%Y-%m-%d',            # 2024-01-15
        '%H:%M',               # 08:30
        '%H:%M:%S',            # 08:30:00
    ]
    
    for fmt in date_formats:
        try:
            datetime.strptime(value_str, fmt)
            return None  # Valid date format
        except ValueError:
            continue
    
    # If no format matched, return error
    return ValidationException(
        message=f'Invalid date/time format for field "{field_name}": {value_str}',
        field=field_name,
        invalid_value=value_str,
    )


def validate_numeric_field(
    value: Any,
    field_name: str,
    allow_negative: bool = True,
) -> Optional[ValidationException]:
    """Validate that a field contains a valid numeric value.
    
    Args:
        value: The value to validate
        field_name: Name of the field being validated
        allow_negative: Whether negative values are allowed
        
    Returns:
        ValidationException if invalid, None if valid
    """
    if value is None or value == '' or value == 'Unknown':
        return None  # Empty values are acceptable (handled as missing)
    
    try:
        float_value = float(value)
        if not allow_negative and float_value < 0:
            return ValidationException(
                message=f'Negative value not allowed for field "{field_name}": {value}',
                field=field_name,
                invalid_value=value,
            )
        return None
    except (ValueError, TypeError):
        return ValidationException(
            message=f'Invalid numeric value for field "{field_name}": {value}',
            field=field_name,
            invalid_value=value,
        )


def validate_status_field(
    value: Any,
    field_name: str,
) -> Optional[ValidationException]:
    """Validate that a status field contains a valid value.
    
    Args:
        value: The status value to validate
        field_name: Name of the field being validated
        
    Returns:
        ValidationException if invalid, None if valid
    """
    if value is None or value == '' or value == 'Unknown':
        return None  # Empty values are acceptable
    
    value_str = str(value).strip().lower()
    if value_str in VALID_STATUSES:
        return None
    
    return ValidationException(
        message=f'Invalid status value for field "{field_name}": {value}',
        field=field_name,
        invalid_value=value_str,
    )


def validate_platform_field(
    value: Any,
    field_name: str,
) -> Optional[ValidationException]:
    """Validate that a platform field contains a valid platform number.
    
    Args:
        value: The platform value to validate
        field_name: Name of the field being validated
        
    Returns:
        ValidationException if invalid, None if valid
    """
    if value is None or value == '' or value == 'Unknown':
        return None  # Empty values are acceptable
    
    try:
        platform_num = int(value)
        if platform_num in VALID_PLATFORMS:
            return None
    except (ValueError, TypeError):
        pass
    
    return ValidationException(
        message=f'Invalid platform value for field "{field_name}": {value}',
        field=field_name,
        invalid_value=value,
    )


def validate_railway_dataset(
    data: Dict[str, Any],
) -> List[ValidationException]:
    """Comprehensive validation of a railway dataset.
    
    Performs structural validation, required field checks, 
    and type validation on all records.
    
    Args:
        data: Dictionary containing dataset information including
               headers and records
    
    Returns:
        List of ValidationException objects describing all errors found
    """
    errors: List[ValidationException] = []
    
    # Step 1: Structural validation
    structure_errors = validate_dataset_structure(data)
    errors.extend(structure_errors)
    
    # If structural errors exist and are severe, stop here
    if any(e.severity == 'critical' for e in structure_errors):
        return errors
    
    # Step 2: Required field validation per row
    # (This would be applied to each record in the actual dataset)
    
    # Step 3: Field-specific validation
    if 'headers' in data and 'records' in data:
        headers: List[str] = data.get('headers', [])
        records: List[Dict[str, Any]] = data.get('records', [])
        
        for idx, record in enumerate(records):
            # Validate required fields in each record
            row_errors = validate_required_fields(record, REQUIRED_RAILWAY_COLUMNS)
            for err in row_errors:
                err.row_index = idx
                errors.append(err)
            
            # Validate date formats
            if 'arrival_time' in record:
                date_err = validate_date_format(record['arrival_time'], 'arrival_time')
                if date_err:
                    date_err.row_index = idx
                    errors.append(date_err)
            
            if 'departure_time' in record:
                date_err = validate_date_format(record['departure_time'], 'departure_time')
                if date_err:
                    date_err.row_index = idx
                    errors.append(date_err)
            
            # Validate numeric fields
            if 'delay_minutes' in record:
                num_err = validate_numeric_field(record['delay_minutes'], 'delay_minutes')
                if num_err:
                    num_err.row_index = idx
                    errors.append(num_err)
            
            if 'passengers' in record:
                num_err = validate_numeric_field(record['passengers'], 'passengers', allow_negative=False)
                if num_err:
                    num_err.row_index = idx
                    errors.append(num_err)
            
            # Validate status
            if 'status' in record:
                status_err = validate_status_field(record['status'], 'status')
                if status_err:
                    status_err.row_index = idx
                    errors.append(status_err)
            
            # Validate platform
            if 'platform' in record:
                platform_err = validate_platform_field(record['platform'], 'platform')
                if platform_err:
                    platform_err.row_index = idx
                    errors.append(platform_err)
    
    return errors