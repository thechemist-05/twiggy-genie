/** The parts of the backend's responses that the pages use. See API_DOCUMENTATION.md. */

export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"] as const;
export const CUISINES = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
] as const;
export const DIETS = [
  ["veg", "Vegetarian"],
  ["jain", "Jain"],
  ["eggetarian", "Eggetarian"],
  ["nonveg", "Non-vegetarian"],
] as const;
export const ALLERGENS = [
  ["dairy", "Dairy"],
  ["egg", "Egg"],
  ["gluten", "Gluten"],
  ["peanut", "Peanut"],
  ["shellfish", "Shellfish"],
  ["soy", "Soy"],
  ["tree_nut", "Tree nuts"],
] as const;

export type Diet = (typeof DIETS)[number][0];
export type VegType = "veg" | "egg" | "nonveg";

export interface Address {
  id: string;
  label: string;
  line1: string;
  city: string;
  location_approximate: boolean;
  is_default: boolean;
}

export interface Profile {
  email: string | null;
  name: string | null;
  city: string;
  diet: Diet;
  allergens: string[];
  unverifiable_allergens: string[];
  default_budget: number | null;
  addresses: Address[];
}

export interface Dish {
  dish_id: string;
  restaurant_id: string;
  name: string;
  price: number;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergens_known: boolean;
  prep_minutes: number;
  rating: number;
  available: boolean;
}

export interface MatchingDish extends Dish {
  eta_minutes: number;
}

export interface MenuDish extends Dish {
  suitable_for_you: boolean;
  conflicts: { code: string; message: string }[];
}

export interface Restaurant {
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  accepting_orders: boolean;
  closed_reason: string | null;
  taking_preorders: boolean;
  opens_at: string | null;
  distance_km: number;
}

export interface RestaurantMatch extends Restaurant {
  matching_dish_count: number;
  dishes: MatchingDish[];
}

export interface SearchResult {
  city: string;
  total_restaurants: number;
  restaurants: RestaurantMatch[];
  notes: string[];
}

export interface Menu {
  restaurant: Restaurant;
  dishes: MenuDish[];
}

export interface Notice {
  code: string;
  message: string;
}

export interface CartLine {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: VegType;
  spice_level: number;
}

export interface Cart {
  restaurant: Restaurant | null;
  items: CartLine[];
  subtotal: number;
  charges: { label: string; amount: number }[];
  total: number;
  eta_minutes: number | null;
  warnings: Notice[];
  changing_order: { order_id: string; scheduled_for: string; address_id: string } | null;
}

export interface DeliveryTimes {
  restaurant_id: string;
  open_hours: string;
  timezone: string;
  days: { date: string; times: string[] }[];
}

export interface Preview extends Omit<Cart, "changing_order"> {
  restaurant: Restaurant;
  eta_minutes: number;
  deliver_at: string | null;
  changes_order_id: string | null;
  delivery_address: { label: string; line1: string; city: string; location_approximate: boolean };
  allergens_avoided: string[];
  needs_second_confirmation: boolean;
  confirmation_id: string;
  expires_at: string;
}

export const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;
/** A pre-order waits as SCHEDULED until its restaurant has to start on it. */
export const PREORDER_STAGES = ["SCHEDULED", ...STAGES.slice(1)] as const;
export type Status = "SCHEDULED" | (typeof STAGES)[number] | "CANCELLED";

export interface Order {
  order_id: string;
  status: Status;
  restaurant_id: string;
  restaurant_name: string;
  items: { dish_id: string; name: string; unit_price: number; quantity: number }[];
  total: number;
  delivery_address: { label: string; line1: string; city: string };
  placed_at: string;
  eta_minutes: number;
  estimated_delivery_at: string | null;
  is_preorder: boolean;
  scheduled_for: string | null;
  can_cancel: boolean;
  can_change: boolean;
  changes_until: string | null;
  problem: string | null;
  status_reason: string | null;
  history: { status: Status; at: string }[];
}

export interface KitchenOrder {
  order_id: string;
  status: Status;
  is_preorder: boolean;
  placed_at: string;
  arrives_at: string | null;
  start_cooking_at: string;
  deliver_at: string;
  items: { dish_id: string; name: string; quantity: number }[];
}

export interface KitchenQueue {
  restaurant_id: string;
  restaurant_name: string;
  open_hours: string;
  now: string;
  active: KitchenOrder[];
  scheduled: KitchenOrder[];
}

export interface Usual {
  restaurant_id: string;
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number; price: number }[];
  times_ordered: number;
  last_ordered_at: string;
  edited: boolean;
  problems: string[];
}

export interface Memory {
  enabled: boolean;
  usuals: Usual[];
}

export interface Suggestions {
  period: string;
  city: string;
  weather: { temperature_c: number; kind: "rain" | "hot" | "cold" | null; source: string } | null;
  dishes: (MatchingDish & { restaurant_name: string; cuisine: string; preorder: boolean })[];
}

export interface ToolActivity {
  id: number;
  name: string;
  label: string;
  status: "running" | "done" | "failed";
  summary?: string;
}

export interface Conversation {
  conversation_id: string;
  awaiting_approval_of: number | null;
  messages: {
    message_id: number;
    role: "user" | "assistant";
    text: string;
    at: string;
    tools: ToolActivity[];
  }[];
}

/** The dish that stands for each cuisine wherever cuisines are listed. */
export const CUISINE_DISH: Record<(typeof CUISINES)[number], string> = {
  Biryani: "Hyderabadi Chicken Biryani",
  Chinese: "Veg Hakka Noodles",
  Desserts: "Gulab Jamun",
  Healthy: "Paneer Tikka Salad",
  "North Indian": "Butter Chicken",
  Seafood: "Crab Masala",
  "South Indian": "Masala Dosa",
  "Street Food": "Pani Puri",
};
