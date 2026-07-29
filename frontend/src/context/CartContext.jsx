import React, { createContext, useContext, useEffect, useState, useMemo, useCallback } from "react";

const CartContext = createContext(null);
const STORAGE_KEY = "cmp_cart_v1";

const readStorage = () => {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
};

const writeStorage = (items) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    /* localStorage disabled — fine to ignore */
  }
};

export const CartProvider = ({ children }) => {
  const [items, setItems] = useState(readStorage);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    writeStorage(items);
  }, [items]);

  const addItem = useCallback((line) => {
    setItems((prev) => {
      const key = `${line.product_id}::${line.variant_sku}`;
      const idx = prev.findIndex((p) => `${p.product_id}::${p.variant_sku}` === key);
      if (idx >= 0) {
        const clone = [...prev];
        clone[idx] = { ...clone[idx], quantity: clone[idx].quantity + line.quantity };
        return clone;
      }
      return [...prev, line];
    });
    setOpen(true);
  }, [setItems, setOpen]);

  const updateQty = useCallback((key, qty) => {
    setItems((prev) =>
      prev
        .map((p) => (`${p.product_id}::${p.variant_sku}` === key ? { ...p, quantity: qty } : p))
        .filter((p) => p.quantity > 0)
    );
  }, [setItems]);

  const removeItem = useCallback((key) => {
    setItems((prev) => prev.filter((p) => `${p.product_id}::${p.variant_sku}` !== key));
  }, [setItems]);

  const clear = useCallback(() => setItems([]), [setItems]);

  const subtotal = useMemo(
    () => items.reduce((s, i) => s + i.unit_price * i.quantity, 0),
    [items]
  );
  const count = useMemo(() => items.reduce((s, i) => s + i.quantity, 0), [items]);

  const value = useMemo(
    () => ({ items, open, setOpen, addItem, updateQty, removeItem, clear, subtotal, count }),
    [items, open, setOpen, addItem, updateQty, removeItem, clear, subtotal, count]
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
};

export const useCart = () => {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used within CartProvider");
  return ctx;
};
