"use client";

import { createContext, use, useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, message } from "./api";
import type { Cart, Profile } from "./types";

interface Shop {
  profile: Profile | null;
  setProfile: (profile: Profile) => void;
  cart: Cart | null;
  setCart: (cart: Cart) => void;
  /** Run a cart change. The answer is always the backend's cart, never a local guess. */
  change: (action: () => Promise<Cart>) => Promise<boolean>;
  /** Add one of a dish. If the cart is from another restaurant, `swap` holds the dish to ask about. */
  add: (dishId: string) => Promise<void>;
  swap: string | null;
  answerSwap: (empty: boolean) => Promise<void>;
  reload: () => Promise<void>;
  busy: boolean;
  cartOpen: boolean;
  setCartOpen: (open: boolean) => void;
  notice: string | null;
  tell: (text: string | null) => void;
}

const ShopContext = createContext<Shop | null>(null);

export function ShopProvider({ children }: { children: React.ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [swap, setSwap] = useState<string | null>(null);
  const [cartOpen, setCartOpen] = useState(false);

  const reload = useCallback(async () => {
    try {
      const [me, mine] = await Promise.all([api.get<Profile>("/me"), api.get<Cart>("/cart")]);
      setProfile(me);
      setCart(mine);
    } catch (error) {
      setNotice(message(error));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the first load of server data
    void reload();
    const refresh = () => document.visibilityState === "visible" && void reload();
    document.addEventListener("visibilitychange", refresh); // the cart may have changed elsewhere
    return () => document.removeEventListener("visibilitychange", refresh);
  }, [reload]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 7000);
    return () => clearTimeout(timer);
  }, [notice]);

  const change = useCallback(async (action: () => Promise<Cart>) => {
    setBusy(true);
    try {
      setCart(await action());
      return true;
    } catch (error) {
      setNotice(message(error));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);

  const add = useCallback(
    async (dishId: string) => {
      const item = { dish_id: dishId, quantity: 1 };
      await change(async () => {
        try {
          return await api.post<Cart>("/cart/items", item);
        } catch (error) {
          if (!(error instanceof ApiError) || error.code !== "DIFFERENT_RESTAURANT") throw error;
          setSwap(dishId);
          return api.get<Cart>("/cart");
        }
      });
    },
    [change],
  );

  const answerSwap = useCallback(
    async (empty: boolean) => {
      const dishId = swap;
      setSwap(null);
      if (!empty || !dishId) return;
      if (await change(() => api.delete<Cart>("/cart"))) await add(dishId);
    },
    [swap, change, add],
  );

  const value = useMemo(
    () => ({
      profile,
      setProfile,
      cart,
      setCart,
      change,
      add,
      swap,
      answerSwap,
      reload,
      busy,
      cartOpen,
      setCartOpen,
      notice,
      tell: setNotice,
    }),
    [profile, cart, change, add, swap, answerSwap, reload, busy, cartOpen, notice],
  );
  return <ShopContext value={value}>{children}</ShopContext>;
}

export function useShop(): Shop {
  const shop = use(ShopContext);
  if (!shop) throw new Error("useShop needs a ShopProvider");
  return shop;
}

export const setQuantity = (dishId: string, quantity: number) =>
  quantity > 0
    ? api.patch<Cart>(`/cart/items/${dishId}`, { quantity })
    : api.delete<Cart>(`/cart/items/${dishId}`);
