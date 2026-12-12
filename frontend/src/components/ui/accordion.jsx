import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "../../lib/utils";

const AccordionContext = React.createContext({
  openValues: [],
  toggleItem: () => {},
});

const AccordionItemContext = React.createContext({
  value: "",
  isOpen: false,
});

function Accordion({
  type = "single",
  collapsible = true,
  defaultValue = "",
  value,
  onValueChange,
  className,
  children,
  ...props
}) {
  const normalize = (val) => {
    if (Array.isArray(val)) return val;
    return val ? [val] : [];
  };

  const [internalValues, setInternalValues] = React.useState(() => normalize(defaultValue));
  const openValues = value !== undefined ? normalize(value) : internalValues;

  const toggleItem = React.useCallback(
    (itemValue) => {
      const currentlyOpen = openValues.includes(itemValue);
      let nextValues;
      if (type === "multiple") {
        nextValues = currentlyOpen
          ? openValues.filter((v) => v !== itemValue)
          : [...openValues, itemValue];
      } else {
        if (currentlyOpen) {
          nextValues = collapsible ? [] : openValues;
        } else {
          nextValues = [itemValue];
        }
      }
      if (value === undefined) {
        setInternalValues(nextValues);
      }
      if (onValueChange) {
        onValueChange(type === "multiple" ? nextValues : nextValues[0] || "");
      }
    },
    [collapsible, onValueChange, openValues, type, value]
  );

  return (
    <AccordionContext.Provider value={{ openValues, toggleItem }}>
      <div className={cn("divide-y divide-white/10", className)} {...props}>
        {children}
      </div>
    </AccordionContext.Provider>
  );
}

function AccordionItem({ value, className, children, ...props }) {
  const { openValues } = React.useContext(AccordionContext);
  const isOpen = openValues.includes(value);

  return (
    <AccordionItemContext.Provider value={{ value, isOpen }}>
      <div
        data-state={isOpen ? "open" : "closed"}
        className={cn("border-white/10", className)}
        {...props}
      >
        {children}
      </div>
    </AccordionItemContext.Provider>
  );
}

function AccordionTrigger({ className, children, ...props }) {
  const { toggleItem } = React.useContext(AccordionContext);
  const { value, isOpen } = React.useContext(AccordionItemContext);

  return (
    <button
      type="button"
      aria-expanded={isOpen}
      data-state={isOpen ? "open" : "closed"}
      onClick={() => toggleItem(value)}
      className={cn(
        "flex w-full items-center justify-between gap-4 py-5 text-left text-sm sm:text-base font-medium text-zinc-100 transition-colors hover:text-white focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-white/30",
        className
      )}
      {...props}
    >
      <span>{children}</span>
      <ChevronDown
        className={cn(
          "h-4 w-4 shrink-0 text-zinc-400 transition-transform duration-200",
          isOpen && "rotate-180 text-zinc-100"
        )}
      />
    </button>
  );
}

function AccordionContent({ className, children, ...props }) {
  const { isOpen } = React.useContext(AccordionItemContext);
  if (!isOpen) return null;

  return (
    <div
      data-state={isOpen ? "open" : "closed"}
      className={cn(
        "pb-5 pr-8 text-sm leading-relaxed text-zinc-400",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export { Accordion, AccordionItem, AccordionTrigger, AccordionContent };
