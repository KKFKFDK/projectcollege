# other/validator.py

import re

class Validator:

    @staticmethod
    def validate_login(login):
        if not login:
            return False, "Логин обязателен"
        elif len(login) < 3:
            return False, "Логин должен содержать минимум 3 символа"
        elif len(login) > 50:
            return False, "Логин должен содержать максимум 50 символов"
        elif not login.replace('_', '').isalnum():
            return False, "Логин может содержать только буквы, цифры и знак подчеркивания"
        return True, None

    @staticmethod
    def validate_password(password):
        if not password:
            return False, "Пароль обязателен"
        elif len(password) < 6:
            return False, "Пароль должен содержать минимум 6 символов"
        elif len(password) > 100:
            return False, "Пароль должен содержать максимум 100 символов"
        return True, None

    @staticmethod
    def validate_password_match(password, confirm_password):
        if password != confirm_password:
            return False, "Пароли не совпадают"
        return True, None

    @staticmethod
    def validate_email(email):
        if not email:
            return True, None

        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_pattern, email):
            return False, "Введите корректный email адрес"
        return True, None

    @staticmethod
    def validate_registration_data(login, password, confirm_password):
        errors = []

        is_valid, error = Validator.validate_login(login)
        if not is_valid:
            errors.append(error)

        is_valid, error = Validator.validate_password(password)
        if not is_valid:
            errors.append(error)

        is_valid, error = Validator.validate_password_match(password, confirm_password)
        if not is_valid:
            errors.append(error)

        return len(errors) == 0, errors

    @staticmethod
    def validate_login_data(login, password):
        errors = []

        if not login:
            errors.append("Логин обязателен")
        elif len(login) < 3:
            errors.append("Логин должен содержать минимум 3 символа")

        if not password:
            errors.append("Пароль обязателен")

        return len(errors) == 0, errors


class ValidationResult:

    def __init__(self):
        self.errors = []
        self.is_valid = True

    def add_error(self, error_message):
        self.errors.append(error_message)
        self.is_valid = False

    def get_errors(self):
        return self.errors

    def flash_errors(self, flash_function):
        for error in self.errors:
            flash_function(error)