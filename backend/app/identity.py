"""居民身份证号格式校验和实训演示账号。"""

import re
from datetime import date

DEMO_USERNAME = 'rail_demo'
DEMO_ID_NUMBER = '000000200001010013'
ID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)


def normalize_id_number(value: str) -> str:
    number = value.strip().upper()
    if not re.fullmatch(r'[0-9]{17}[0-9X]', number):
        raise ValueError('请输入18位身份证号，末位可为 X')
    try:
        birthday = date.fromisoformat(number[6:14])
    except ValueError as error:
        raise ValueError('身份证号中的出生日期无效') from error
    if birthday > date.today():
        raise ValueError('身份证号中的出生日期无效')
    checksum = sum(int(digit) * weight for digit, weight in zip(number[:17], ID_WEIGHTS))
    if number[-1] != '10X98765432'[checksum % 11]:
        raise ValueError('身份证号校验位不正确')
    return number
