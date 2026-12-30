def to_xarray(self):
    import xarray as xr

    return xr.DataArray(self.values, dims=self.dims, coords=self._checked(), attrs=self.attrs.copy(), name=self.name)
