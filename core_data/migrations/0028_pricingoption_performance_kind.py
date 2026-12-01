from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('core_data', '0027_move_individual_grants_to_groups')]
    operations = [migrations.AddField(model_name='pricingoption', name='performance_kind',
        field=models.CharField(blank=True, default='', max_length=20, choices=[
            ('', 'Automatic / review if ambiguous'), ('group_package', 'Group package'),
            ('group_single', 'Single group class'), ('private', 'Private class or package'),
            ('massage', 'Massage or massage package')]))]
