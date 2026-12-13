import type { Config } from "tailwindcss";
export default {
  darkMode: "class",
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#16201D", forest: {50:"#EFF5FB",100:"#DCE9F7",500:"#2E6EA6",600:"#245A8A",700:"#1C4B78",800:"#173F73",900:"#102C52"},
        gold: {50:"#FFF9ED",100:"#FEF0CF",400:"#F3B24E",500:"#E99B25",600:"#C97A12"}
      },
      boxShadow: { card: "0 1px 2px rgba(13,45,37,.04), 0 10px 35px rgba(13,45,37,.06)", float: "0 18px 60px rgba(8,35,29,.15)" },
      borderRadius: {"2xl":"1.15rem", "3xl":"1.65rem"}
    }
  },
  plugins: []
} satisfies Config;
