def to_dataframe(self):
    import pandas as pd

    axes = self._checked()
    if self.ndim == 2:
        return pd.DataFrame(self.values, index=axes.get("y"), columns=axes.get("x"))
    return pd.DataFrame({self.name: self.values.reshape(-1)}, index=axes.get("x"))
