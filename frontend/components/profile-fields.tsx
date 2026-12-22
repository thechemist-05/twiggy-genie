"use client";

import { ALLERGENS, CITIES, DIETS } from "@/lib/types";

const KNOWN: string[] = ALLERGENS.map(([code]) => code);

interface Values {
  name?: string | null;
  city?: string;
  diet?: string;
  allergens?: string[];
  default_budget?: number | null;
}

/** Uncontrolled fields, read with `readProfile` when the form is sent. */
export function ProfileFields({ values = {} }: { values?: Values }) {
  const other = values.allergens?.filter((code) => !KNOWN.includes(code)) ?? [];
  return (
    <>
      <Field label="Your name">
        <input
          name="name"
          className="field"
          required
          maxLength={80}
          autoComplete="name"
          defaultValue={values.name ?? ""}
        />
      </Field>
      <Field label="City">
        <select name="city" className="field" required defaultValue={values.city ?? ""}>
          <option value="" disabled>
            Choose your city
          </option>
          {CITIES.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
      </Field>
      <fieldset>
        <legend className="font-semibold">What do you eat?</legend>
        <div className="mt-1 flex flex-wrap gap-2">
          {DIETS.map(([code, label]) => (
            <Choice
              key={code}
              type="radio"
              name="diet"
              value={code}
              label={label}
              checked={values.diet === code}
            />
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="font-semibold">Any allergies?</legend>
        <p className="text-base text-soft">
          Dishes that list these are never added to your cart, by you or by Genie.
        </p>
        <div className="mt-1 flex flex-wrap gap-2">
          {ALLERGENS.map(([code, label]) => (
            <Choice
              key={code}
              type="checkbox"
              name="allergens"
              value={code}
              label={label}
              checked={values.allergens?.includes(code)}
            />
          ))}
        </div>
        <label className="mt-2 block text-base">
          Another allergy
          <input
            name="other_allergens"
            className="field mt-1"
            maxLength={200}
            defaultValue={other.join(", ")}
            placeholder="sesame, mustard"
            aria-describedby="other-allergy-note"
          />
        </label>
        <p id="other-allergy-note" className="mt-1 text-base text-soft">
          Menus list only the seven above. For any other allergy we cannot tell which dishes are
          safe, so ordering is blocked.
        </p>
      </fieldset>
      <Field label="Usual budget for one order, in rupees (optional)">
        <input
          name="default_budget"
          className="field"
          type="number"
          inputMode="numeric"
          min={1}
          max={100000}
          step={1}
          defaultValue={values.default_budget ?? ""}
        />
      </Field>
    </>
  );
}

export function readProfile(form: FormData) {
  const other = String(form.get("other_allergens") ?? "").split(",");
  const budget = String(form.get("default_budget") ?? "").trim();
  return {
    name: String(form.get("name")).trim(),
    city: form.get("city"),
    diet: form.get("diet"),
    allergens: [...form.getAll("allergens").map(String), ...other]
      .map((a) => a.trim())
      .filter(Boolean),
    default_budget: budget ? Number(budget) : null,
  };
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{label}</span>
      {children}
    </label>
  );
}

function Choice(props: {
  type: "radio" | "checkbox";
  name: string;
  value: string;
  label: string;
  checked?: boolean;
}) {
  return (
    <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-line bg-card px-3 has-checked:border-leaf has-checked:bg-leaf-tint has-checked:font-semibold has-focus-visible:outline-3 has-focus-visible:outline-turmeric">
      <input
        type={props.type}
        name={props.name}
        value={props.value}
        required={props.type === "radio"}
        defaultChecked={props.checked}
        className="accent-leaf outline-none"
      />
      {props.label}
    </label>
  );
}
