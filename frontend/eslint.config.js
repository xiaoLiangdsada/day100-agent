import js from '@eslint/js'
import globals from 'globals'
import hooks from 'eslint-plugin-react-hooks'
import ts from 'typescript-eslint'
export default ts.config(js.configs.recommended, ...ts.configs.recommended, {
 files:['{app,admin}/src/**/*.{ts,tsx}'], languageOptions:{globals:globals.browser},plugins:{'react-hooks':hooks},
 rules: hooks.configs.recommended.rules
})
