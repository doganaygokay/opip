import { useMemo } from "react";
import { COLOR_TOKENS, type Colors } from "../utils/charts";
import { useTheme } from "./useTheme";

/** Values of the color variables, for drawing on a canvas. */
export function useColors(): Colors {
  const { dark } = useTheme();
  return useMemo(() => {
    const style = getComputedStyle(document.documentElement);
    return Object.fromEntries(
      COLOR_TOKENS.map((token) => [token, style.getPropertyValue(token).trim()]),
    ) as Colors;
    // The theme decides the values of the variables.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dark]);
}
