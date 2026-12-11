from django.db import migrations


BRAND_NAMES = [
    'Aster Home',
    'BluePeak Apparel',
    'Cedar & Stone',
    'Daylight Market',
    'Evergreen Goods',
    'Fable & Form',
    'Golden Hour',
    'Harbor House',
    'Indigo Trail',
    'Juniper Lane',
    'Kindred Kitchen',
    'Lumen Living',
    'Maple & Main',
    'Northstar Outfitters',
    'Oak & Olive',
    'Pine & Poppy',
    'Quiet Current',
    'Riverbend Supply',
    'Silver Fern',
    'TrueNorth Tech',
    'Urban Orchard',
    'Violet & Vine',
    'Willow Works',
    'Yonder Goods',
    'Zephyr Home',
]


def rename_sample_brands(apps, schema_editor):
    Brand = apps.get_model('roster', 'Brand')
    for number, name in enumerate(BRAND_NAMES, start=1):
        Brand.objects.filter(name=f'Brand {number}').update(name=name)


def restore_sample_brand_names(apps, schema_editor):
    Brand = apps.get_model('roster', 'Brand')
    for number, name in enumerate(BRAND_NAMES, start=1):
        Brand.objects.filter(name=name).update(name=f'Brand {number}')


class Migration(migrations.Migration):

    dependencies = [
        ('roster', '0002_employeeassignment_coverage_role_and_more'),
    ]

    operations = [
        migrations.RunPython(rename_sample_brands, restore_sample_brand_names),
    ]
