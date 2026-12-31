"""Offline tests for Earth Engine helpers."""


def test_scale_factor_uses_sentinel_reflectance_scale():
    import pysatgeo

    class FakeImage:
        def multiply(self, factor):
            return factor

    assert pysatgeo.apply_scale_factor_ee(FakeImage()) == 0.0001
