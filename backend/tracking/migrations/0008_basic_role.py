from django.db import migrations


def add_basic_role(apps, schema_editor):
    AccessRole = apps.get_model('tracking', 'AccessRole')
    AccessRole.objects.get_or_create(code='basic', defaults={
        'name': 'Basic user', 'role_set': 'COMMON', 'color': '#64748b', 'is_builtin': True,
        'description': 'Self-registered account; minimal access until the admin assigns a role'})


class Migration(migrations.Migration):
    dependencies = [('tracking', '0007_access_control')]
    operations = [migrations.RunPython(add_basic_role, migrations.RunPython.noop)]
