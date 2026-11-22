from django.db import migrations

# Freeze the fields at this migration's state; later capability additions must not
# change the meaning of this one-time preservation of existing access.
def move_grants(apps, schema_editor):
    UserProfile = apps.get_model('core_data', 'UserAccessProfile')
    GroupProfile = apps.get_model('core_data', 'GroupAccessProfile')
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('core_data', 'CustomUser')
    db = schema_editor.connection.alias
    flags = [f.name for f in GroupProfile._meta.fields if f.name.startswith('can_')]
    for profile in UserProfile.objects.using(db).all().iterator():
        grants = {name: True for name in flags if getattr(profile, name)}
        if not grants:
            continue
        # A distinct group preserves each user's access without granting it to peers.
        base = f'Individual access migrated {profile.user_id}'
        name = base
        suffix = 1
        while Group.objects.using(db).filter(name=name).exists():
            name = f'{base} ({suffix})'
            suffix += 1
        group = Group.objects.using(db).create(name=name)
        GroupProfile.objects.using(db).create(group_id=group.pk, **grants)
        user = User.objects.using(db).get(pk=profile.user_id)
        user.groups.add(group)
        UserProfile.objects.using(db).filter(pk=profile.pk).update(**dict.fromkeys(grants, False), revision=profile.revision + 1)

class Migration(migrations.Migration):
    dependencies = [('core_data', '0026_groupaccessprofile_can_view_data_and_more')]
    operations = [migrations.RunPython(move_grants, migrations.RunPython.noop)]
