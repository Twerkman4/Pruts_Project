from django.core.exceptions import ValidationError
from django.db import models


class LibraryStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    RELEASED = "released", "Released"


class FactorLibraryVersion(models.Model):
    """A versioned set of emission factors, for example 'Cornerstone EEIO v1-2026'.

    Reference data, shared by all tenants. Once released it can never change, so every calculation
    that points to it can be reproduced. The database enforces this (see migration 0002).
    """

    name = models.CharField(max_length=200)
    source = models.CharField(max_length=300)
    version = models.CharField(max_length=50)
    source_url = models.URLField(max_length=500, blank=True)
    file_name = models.CharField(max_length=200, blank=True, help_text="File in reference/factors/")
    published_on = models.DateField(null=True, blank=True)
    file_sha256 = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=10, choices=LibraryStatus.choices, default=LibraryStatus.DRAFT)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["name", "version"], name="unique_library_version")]

    @property
    def is_released(self):
        return self.status == LibraryStatus.RELEASED

    def __str__(self):
        return f"{self.name} {self.version}"


class EmissionFactor(models.Model):
    library_version = models.ForeignKey(FactorLibraryVersion, on_delete=models.PROTECT, related_name="factors")
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=300)
    location = models.CharField(max_length=10, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    unit = models.CharField(max_length=50, help_text="For example 'kg CO2e/USD' or 'kg CO2e/kWh'")
    value = models.DecimalField(max_digits=24, decimal_places=12)
    price_basis = models.CharField(max_length=20, blank=True, help_text="Producer or purchaser price (spend-based only)")
    gwp_set = models.CharField(max_length=20, blank=True, help_text="For example 'IPCC AR6'")
    basis = models.CharField(max_length=50, blank=True, help_text="Which part of the source value, for example 'combustion (TTW)'")
    energy_mj_per_unit = models.DecimalField(max_digits=24, decimal_places=12, null=True, blank=True)
    biogenic_per_unit = models.DecimalField(max_digits=24, decimal_places=12, null=True, blank=True)
    source_value = models.CharField(max_length=100, blank=True, help_text="The value as printed in the source, when it was converted")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["library_version", "code", "location", "year", "price_basis"], name="unique_factor_in_library"
            )
        ]

    def clean(self):
        if self.library_version_id and self.library_version.is_released:
            raise ValidationError("This factor library version is released and cannot change.")

    def __str__(self):
        return f"{self.code} {self.location} {self.year}: {self.value} {self.unit}"


class EeioSector(models.Model):
    """A sector of a spend-based (EEIO) factor library, with the description from the source file."""

    library_version = models.ForeignKey(FactorLibraryVersion, on_delete=models.PROTECT, related_name="eeio_sectors")
    code = models.CharField(max_length=10)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    has_factors = models.BooleanField(default=True, help_text="False when the source file has no factors for this sector")
    is_blocked = models.BooleanField(default=False, help_text="Energy and fuel sectors: already in scope 1 and 2")

    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["library_version", "code"], name="unique_eeio_sector")]

    def __str__(self):
        return f"{self.code} {self.name}"


class EeioLocation(models.Model):
    """A country of a spend-based (EEIO) factor library (ISO 3166-1 alpha-3)."""

    library_version = models.ForeignKey(FactorLibraryVersion, on_delete=models.PROTECT, related_name="eeio_locations")
    code = models.CharField(max_length=3)
    name = models.CharField(max_length=100)
    has_country_factors = models.BooleanField()

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["library_version", "code"], name="unique_eeio_location")]

    def __str__(self):
        return f"{self.code} {self.name}"


class ExchangeRate(models.Model):
    """Local currency units per US dollar, as published with a spend-based factor library."""

    library_version = models.ForeignKey(FactorLibraryVersion, on_delete=models.PROTECT, related_name="exchange_rates")
    currency = models.CharField(max_length=3)
    year = models.PositiveSmallIntegerField()
    units_per_usd = models.DecimalField(max_digits=24, decimal_places=12)

    class Meta:
        ordering = ["currency"]
        constraints = [
            models.UniqueConstraint(fields=["library_version", "currency", "year"], name="unique_exchange_rate"),
            models.CheckConstraint(condition=models.Q(units_per_usd__gt=0), name="exchange_rate_positive"),
        ]

    def __str__(self):
        return f"{self.currency} {self.year}: {self.units_per_usd} per USD"
