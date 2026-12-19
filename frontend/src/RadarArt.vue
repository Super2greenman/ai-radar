<template>
  <svg viewBox="0 0 320 300" aria-hidden="true" class="scope">
    <defs>
      <linearGradient id="beam" x1="0" y1="1" x2="1" y2="0">
        <stop stop-color="#12dcba" stop-opacity=".02" />
        <stop offset="1" stop-color="#61f8da" stop-opacity=".5" />
      </linearGradient>
      <pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".85" fill="#a7fff0" opacity=".32" />
      </pattern>
    </defs>
    <g transform="translate(160 150)">
      <circle r="147" fill="url(#dots)" />
      <g fill="none" stroke="#52dfcc" stroke-opacity=".38">
        <circle v-for="n of 4" :key="n" :r="n * 32" />
        <circle r="137" stroke-dasharray="1 7" />
        <path
          d="M-144 0H144M0-144V144M-96 -96L96 96M-96 96L96 -96"
          stroke-opacity=".2"
        />
      </g>
      <path d="M0 0L128 0A128 128 0 0 0 58 -114Z" fill="url(#beam)" />
      <path d="M0 0L58 -114" stroke="#57ffdc" stroke-width="2" />
      <g
        fill="#55ffde"
        v-for="p in [
          [-61, -34],
          [34, -76],
          [22, 16],
          [87, 42],
          [-35, 88],
        ]"
        :key="p.join()"
        :transform="'translate(' + p.join(' ') + ')'"
      >
        <circle r="9" opacity=".16" />
        <circle r="3" />
      </g>
    </g>
  </svg>
</template>
