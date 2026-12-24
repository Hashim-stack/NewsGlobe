import { createContext, useContext } from "react";

export const ColorMode = createContext({ mode: "light", toggleMode: () => {} });
export const useColorMode = () => useContext(ColorMode);
