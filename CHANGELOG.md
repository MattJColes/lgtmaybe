# Changelog

## [4.17.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.17.0...lgtmaybe-v4.17.1) (2027-01-02)


### Bug Fixes

* **triage:** stop calling skipped files low-risk in the summary ([#1217](https://github.com/MattJColes/lgtmaybe/issues/1217)) ([27b725b](https://github.com/MattJColes/lgtmaybe/commit/27b725b71247f2b6b21fa2619fdfddcd0690c025))

## [4.17.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.16.0...lgtmaybe-v4.17.0) (2027-01-01)


### Features

* **azure-devops:** support PR labels on the Azure DevOps adapter ([#1216](https://github.com/MattJColes/lgtmaybe/issues/1216)) ([bfead56](https://github.com/MattJColes/lgtmaybe/commit/bfead566ccc3f318c66ffaf105f52afc3e9d2921))
* **cli:** add lgtmaybe doctor setup diagnostics ([#1161](https://github.com/MattJColes/lgtmaybe/issues/1161)) ([ce6b127](https://github.com/MattJColes/lgtmaybe/commit/ce6b127ed512fc2c79e22d62e64ea64a187d9912))
* **cli:** config show with layer provenance and --defaults ([#1168](https://github.com/MattJColes/lgtmaybe/issues/1168)) ([874ddc4](https://github.com/MattJColes/lgtmaybe/commit/874ddc41fb8d4cff34e93894a92cd044e4c3a40b))
* **cli:** curate config set keys with did-you-mean ([#1164](https://github.com/MattJColes/lgtmaybe/issues/1164)) ([5201638](https://github.com/MattJColes/lgtmaybe/commit/52016382340783b544975f7eeac91a45a1f4af28))
* **gitlab:** skip a rebased head whose diff is unchanged ([#1214](https://github.com/MattJColes/lgtmaybe/issues/1214)) ([da4d627](https://github.com/MattJColes/lgtmaybe/commit/da4d62772294a66284d753d2b82141a072ab09bd))


### Bug Fixes

* **astgrep:** resolve Python module and class constants as symbols ([#1213](https://github.com/MattJColes/lgtmaybe/issues/1213)) ([1a0a949](https://github.com/MattJColes/lgtmaybe/commit/1a0a949c8252eb0dd30e8c2f5aa542ebc3ba3522))
* **azure:** post finding threads against the common commit comparison ([#1186](https://github.com/MattJColes/lgtmaybe/issues/1186)) ([5304215](https://github.com/MattJColes/lgtmaybe/commit/530421514751568eccad75dd46398f6a209048c3))
* **cli:** apply fast preset reflect sibling to the review config ([#1165](https://github.com/MattJColes/lgtmaybe/issues/1165)) ([247d878](https://github.com/MattJColes/lgtmaybe/commit/247d878f84579d1f32698203e0af9719e9d55d36))
* **cli:** keep a configured api_base when config init re-runs for the same provider ([#1202](https://github.com/MattJColes/lgtmaybe/issues/1202)) ([83f261e](https://github.com/MattJColes/lgtmaybe/commit/83f261e7f80c77e1063c26ad3e63c1e53bde299e))
* **cli:** redact registered secrets from failure notices and CLI errors ([#1169](https://github.com/MattJColes/lgtmaybe/issues/1169)) ([15ae054](https://github.com/MattJColes/lgtmaybe/commit/15ae054b21cc6cfcba9525c0f37ead2a9969efbd))
* **comments:** escape overview author and markdown links in prose ([#1180](https://github.com/MattJColes/lgtmaybe/issues/1180)) ([83e94e7](https://github.com/MattJColes/lgtmaybe/commit/83e94e7c60151761984f84528935b073c83bf399))
* **config:** never echo config values in validation errors ([#1172](https://github.com/MattJColes/lgtmaybe/issues/1172)) ([ad8a9a6](https://github.com/MattJColes/lgtmaybe/commit/ad8a9a6f72d2225e3b8ba3ab308b9b52e8f811e5))
* **config:** report a corrupt user config as a clean error ([#1193](https://github.com/MattJColes/lgtmaybe/issues/1193)) ([e624e4e](https://github.com/MattJColes/lgtmaybe/commit/e624e4ee6c24bbc5db498ce3ca0e5342e469de08))
* **config:** validate grouped field validators in config set ([#1194](https://github.com/MattJColes/lgtmaybe/issues/1194)) ([60c1b01](https://github.com/MattJColes/lgtmaybe/commit/60c1b01d263bf8b56967ecc70ec44b722501a93a))
* **contradictions:** parse shown lines with the shared diff walker ([#1197](https://github.com/MattJColes/lgtmaybe/issues/1197)) ([3aa622d](https://github.com/MattJColes/lgtmaybe/commit/3aa622d6731bfa5a5dfb3a7be5e01de3cf226a28))
* **diff:** keep trailing-newline changes in built patches and reversed text ([#1187](https://github.com/MattJColes/lgtmaybe/issues/1187)) ([eb7a764](https://github.com/MattJColes/lgtmaybe/commit/eb7a764d9c32d158be83624db3a9f9710485d271))
* **doctor:** accept the LGTMAYBE_API_KEY override ([#1201](https://github.com/MattJColes/lgtmaybe/issues/1201)) ([457f5d8](https://github.com/MattJColes/lgtmaybe/commit/457f5d8930fc29c6199f9924c0f1bb34d04b356a))
* **engine:** cap stated intent and spec claims, reserve per-batch blocks in the batch budget ([#1173](https://github.com/MattJColes/lgtmaybe/issues/1173)) ([4f26697](https://github.com/MattJColes/lgtmaybe/commit/4f2669712fbb64a1ae900de98129dba738301b53))
* **engine:** carry static-analysis hints for files cut by the cap ([#1211](https://github.com/MattJColes/lgtmaybe/issues/1211)) ([cd3af9e](https://github.com/MattJColes/lgtmaybe/commit/cd3af9e1f5b42f76e0622863b91b2319ae52dc11))
* **engine:** keep deterministic co-change findings when every model call fails ([#1183](https://github.com/MattJColes/lgtmaybe/issues/1183)) ([1f69739](https://github.com/MattJColes/lgtmaybe/commit/1f69739a596132e23b5903343a3b2a45c3df385d))
* **engine:** redact armored PGP private key blocks ([#1171](https://github.com/MattJColes/lgtmaybe/issues/1171)) ([a585023](https://github.com/MattJColes/lgtmaybe/commit/a585023d96439df1260b8ef821f917376926e427))
* **engine:** redact finding JSON and repair replies before sending to a model ([#1170](https://github.com/MattJColes/lgtmaybe/issues/1170)) ([9df71af](https://github.com/MattJColes/lgtmaybe/commit/9df71af31be2affecdf78ef165ef9d7bd9dffefb))
* **engine:** run the no-lens guard after evidence-gated lenses are added ([#1182](https://github.com/MattJColes/lgtmaybe/issues/1182)) ([1231218](https://github.com/MattJColes/lgtmaybe/commit/123121832d755efe8d894a49c80d3f365b0344e1))
* **engine:** snap anchors quoted from the neutralised diff ([#1178](https://github.com/MattJColes/lgtmaybe/issues/1178)) ([39a0584](https://github.com/MattJColes/lgtmaybe/commit/39a058472d062a31031ea2ef9a12b32b94943ef8))
* **gitea:** bind inline reviews to the reviewed head commit ([#1200](https://github.com/MattJColes/lgtmaybe/issues/1200)) ([cae1d7a](https://github.com/MattJColes/lgtmaybe/commit/cae1d7a30419fe59edaa0ce5d079553b3557e3d5))
* **gitea:** paginate conversation and review comment listings ([#1185](https://github.com/MattJColes/lgtmaybe/issues/1185)) ([2ea5d48](https://github.com/MattJColes/lgtmaybe/commit/2ea5d48e5fbb9abbec800babc857cc3df95dff77))
* **github:** keep the prior review watermark on an incomplete update ([#1175](https://github.com/MattJColes/lgtmaybe/issues/1175)) ([13e880a](https://github.com/MattJColes/lgtmaybe/commit/13e880a757109cbe3a0461f2a0088d702e17a25d))
* **github:** post new inline comments before replacing the summary ([#1204](https://github.com/MattJColes/lgtmaybe/issues/1204)) ([b0b7f4d](https://github.com/MattJColes/lgtmaybe/commit/b0b7f4d364e682bf35b81093b1dbc79aaf8726a6))
* **github:** resolve relative pagination Link targets ([#1199](https://github.com/MattJColes/lgtmaybe/issues/1199)) ([295094b](https://github.com/MattJColes/lgtmaybe/commit/295094b14d3c010d63e576e832ee2374939c6dce))
* **github:** retry rate-limited file reads and surface auth failures ([#1205](https://github.com/MattJColes/lgtmaybe/issues/1205)) ([c9c2573](https://github.com/MattJColes/lgtmaybe/commit/c9c2573fe3fddf959b8b8e6b2d442e473c01e033))
* **lenses:** keep an explicit categories list out of the fast preset grouping ([#1181](https://github.com/MattJColes/lgtmaybe/issues/1181)) ([1bcd421](https://github.com/MattJColes/lgtmaybe/commit/1bcd421fc5260ade15a8f231fbf2ad84b498fc49))
* **notices:** fall back on any summary_template format error ([#1189](https://github.com/MattJColes/lgtmaybe/issues/1189)) ([8ee9f58](https://github.com/MattJColes/lgtmaybe/commit/8ee9f58b8c8986266515629630714b2a946d711c))
* **parse:** do not let a quoted empty envelope hide real findings ([#1177](https://github.com/MattJColes/lgtmaybe/issues/1177)) ([a8abc1d](https://github.com/MattJColes/lgtmaybe/commit/a8abc1d85265d6f2c14daaa1acc690f46aa22e3b))
* **parse:** do not read a trailing prose bracket as truncation ([#1198](https://github.com/MattJColes/lgtmaybe/issues/1198)) ([1f4e114](https://github.com/MattJColes/lgtmaybe/commit/1f4e114526acfb0b3abd8a39d831faef6b5d3081))
* **providers:** honour OLLAMA_API_BASE for ollama ([#1188](https://github.com/MattJColes/lgtmaybe/issues/1188)) ([f44407a](https://github.com/MattJColes/lgtmaybe/commit/f44407a11871b299483c971985bc0fd2163431db))
* **providers:** store rejected params immutably so shared reads cannot race ([#1192](https://github.com/MattJColes/lgtmaybe/issues/1192)) ([9fbce3c](https://github.com/MattJColes/lgtmaybe/commit/9fbce3cc0e7e8bbe57649ff7a624f080fcf8db9e))
* **recovery:** bound the lower-effort ladder on a recovery call ([#1184](https://github.com/MattJColes/lgtmaybe/issues/1184)) ([87f1386](https://github.com/MattJColes/lgtmaybe/commit/87f1386bf044b4c8fb2813472ece5246e8312a8e))
* **reflect:** accept a deferral row that omits keep ([#1203](https://github.com/MattJColes/lgtmaybe/issues/1203)) ([20e8555](https://github.com/MattJColes/lgtmaybe/commit/20e8555cd5575c42b21685e00ffcd3f26b92fb29))
* **reflect:** accept a quoted fragment repeated on one line ([#1195](https://github.com/MattJColes/lgtmaybe/issues/1195)) ([8618c35](https://github.com/MattJColes/lgtmaybe/commit/8618c35a17335bc6592caa6aa2fa36887b867208))
* **reflect:** charge grounding wrapper prose and fetched headers to the budget ([#1210](https://github.com/MattJColes/lgtmaybe/issues/1210)) ([5f9b841](https://github.com/MattJColes/lgtmaybe/commit/5f9b841ed49af0dc688451095306cca00f26915d))
* **repair:** fit the reformat reply inside max_input_tokens ([#1208](https://github.com/MattJColes/lgtmaybe/issues/1208)) ([e58476d](https://github.com/MattJColes/lgtmaybe/commit/e58476dda8e8e6d51df7614c4ae5ff025c345e82))
* **retrieval:** size fetched context to what the rerun request has left ([#1209](https://github.com/MattJColes/lgtmaybe/issues/1209)) ([fff5a34](https://github.com/MattJColes/lgtmaybe/commit/fff5a34255bc0a39fde37afa0696ba046cd7720c))
* **risk:** apply core paths to files without an importer count ([#1167](https://github.com/MattJColes/lgtmaybe/issues/1167)) ([81cc51a](https://github.com/MattJColes/lgtmaybe/commit/81cc51a97c9c8a6d1b3415f18e1336cb8d13cc64))
* **selftalk:** require a self-reference before dropping corrupted-output prose ([#1190](https://github.com/MattJColes/lgtmaybe/issues/1190)) ([edd217b](https://github.com/MattJColes/lgtmaybe/commit/edd217b7ff677289ec62e788a7c4448253a34f6f))
* **slash:** stop a one-line code fence hiding an /ask JSON envelope ([#1191](https://github.com/MattJColes/lgtmaybe/issues/1191)) ([3e8deeb](https://github.com/MattJColes/lgtmaybe/commit/3e8deebbc94fd1a856ba6118d20e894d2d747d3d))
* **specs:** ignore specs a PR deletes or archives ([#1174](https://github.com/MattJColes/lgtmaybe/issues/1174)) ([c29ec81](https://github.com/MattJColes/lgtmaybe/commit/c29ec81d2a1135f1103e68a451ca6f4d47c350e4))
* **static-analysis:** skip corpus paths the OS refuses to write ([#1206](https://github.com/MattJColes/lgtmaybe/issues/1206)) ([6de34d6](https://github.com/MattJColes/lgtmaybe/commit/6de34d6e959b867cf1a9051c15ef2b6a54e0835e))
* **syntax:** catch parameter redeclaration in single-parameter arrow functions ([#1196](https://github.com/MattJColes/lgtmaybe/issues/1196)) ([757bb05](https://github.com/MattJColes/lgtmaybe/commit/757bb05bcdcf72d0894143f9153708366a70b4fe))
* **triage:** escalate files whose diff carries a redacted secret ([#1176](https://github.com/MattJColes/lgtmaybe/issues/1176)) ([d4bfbdd](https://github.com/MattJColes/lgtmaybe/commit/d4bfbdddb2f097752b80cab8d17f5ab9e22091b4))
* **triage:** fit the candidate prompt inside max_input_tokens ([#1207](https://github.com/MattJColes/lgtmaybe/issues/1207)) ([8ec4d3f](https://github.com/MattJColes/lgtmaybe/commit/8ec4d3fcb15f0429979f898065050063bd3bb552))
* **worktree:** accept a path differing only in case on a case-insensitive volume ([#1212](https://github.com/MattJColes/lgtmaybe/issues/1212)) ([004fcee](https://github.com/MattJColes/lgtmaybe/commit/004fceeb33a07e92effbd867d0afc18096cd8dd6))

## [4.16.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.15.0...lgtmaybe-v4.16.0) (2027-01-01)


### Features

* **mcp:** register lgtmaybe-reviewer for Hermes, DeepSeek Harness and Antigravity ([#1157](https://github.com/MattJColes/lgtmaybe/issues/1157)) ([608c1e6](https://github.com/MattJColes/lgtmaybe/commit/608c1e62ef77a3ddfdff872e6a5161b46855dc5e))
* **mcp:** register reviews for ZCode, Zed, VS Code and WebStorm ([#1159](https://github.com/MattJColes/lgtmaybe/issues/1159)) ([eedc8b9](https://github.com/MattJColes/lgtmaybe/commit/eedc8b9aa5ef3b13757104c44712595acde7115e))


### Bug Fixes

* **mcp:** keep review tools out of OMP lens subagents ([#1160](https://github.com/MattJColes/lgtmaybe/issues/1160)) ([bb8e8a7](https://github.com/MattJColes/lgtmaybe/commit/bb8e8a7847b151136b2fe1c207d347e52fc0386d))

## [4.15.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.14.0...lgtmaybe-v4.15.0) (2027-01-01)


### Features

* **mcp:** install and remove agent-native reviews for five clients ([#1155](https://github.com/MattJColes/lgtmaybe/issues/1155)) ([3d5aaf6](https://github.com/MattJColes/lgtmaybe/commit/3d5aaf61c394b506045409f205d56c518e5c6379))
* **mcp:** run local reviews using the coding agent’s session ([#1154](https://github.com/MattJColes/lgtmaybe/issues/1154)) ([dfd4f04](https://github.com/MattJColes/lgtmaybe/commit/dfd4f04e65fcf9a7994a9a71051cd2076507c800))


### Bug Fixes

* **mcp:** release setup locks after interrupted installs ([#1156](https://github.com/MattJColes/lgtmaybe/issues/1156)) ([3c0ef29](https://github.com/MattJColes/lgtmaybe/commit/3c0ef2935f6a40b2d50db519ed4e858af2c4331d))


### Documentation

* correct incremental review support for Gitea, Forgejo and Codeberg ([#1153](https://github.com/MattJColes/lgtmaybe/issues/1153)) ([74c7b05](https://github.com/MattJColes/lgtmaybe/commit/74c7b056f5166e8b0913388f17f0e802e21f4bc6))
* remove remaining Forgejo and Codeberg preview labels ([#1151](https://github.com/MattJColes/lgtmaybe/issues/1151)) ([4e12af5](https://github.com/MattJColes/lgtmaybe/commit/4e12af532364a57fdfe1ca36232cc197fd031026))

## [4.14.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.13.3...lgtmaybe-v4.14.0) (2027-01-01)


### Features

* review incremental pushes on Gitea, Forgejo and Codeberg ([#1149](https://github.com/MattJColes/lgtmaybe/issues/1149)) ([c341325](https://github.com/MattJColes/lgtmaybe/commit/c34132594ff10bc136d024ae8adde5e036cf48b1)), refs [#1140](https://github.com/MattJColes/lgtmaybe/issues/1140)

## [4.13.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.13.2...lgtmaybe-v4.13.3) (2027-01-01)


### Bug Fixes

* **engine:** reserve both retry prompts at the size the provider reported ([9203bd0](https://github.com/MattJColes/lgtmaybe/commit/9203bd0496abce0bf19e079d8505440a23becf06))
* **homebrew:** install the release by wheel URL, not index lookup ([#1138](https://github.com/MattJColes/lgtmaybe/issues/1138)) ([c8fea3e](https://github.com/MattJColes/lgtmaybe/commit/c8fea3ec5be2df157306708415b735254282e2c3))
* **provider:** keep a lower effort after a route rejects the configured level ([b1b3253](https://github.com/MattJColes/lgtmaybe/commit/b1b3253c4a707cb84a95fc65a5254e4d2b5c1340))
* **provider:** recognise contracted and value-first effort refusals ([1e0753e](https://github.com/MattJColes/lgtmaybe/commit/1e0753e6fea0af1892bb7602b5847543cdb6dcc9))
* **spec:** keep deferred work after a blank line under the heading ([#1144](https://github.com/MattJColes/lgtmaybe/issues/1144)) ([1eab61f](https://github.com/MattJColes/lgtmaybe/commit/1eab61fac469cb1657b0faa1b342a210c6752cb4))


### Documentation

* graduate Forgejo and Codeberg support from preview ([#1148](https://github.com/MattJColes/lgtmaybe/issues/1148)) ([288a5e4](https://github.com/MattJColes/lgtmaybe/commit/288a5e48d9fa457f00beb85ec91cef0bd2189840))
* refresh model benchmarks and compare Sonnet 5.5 with 5.6 ([#1147](https://github.com/MattJColes/lgtmaybe/issues/1147)) ([537a06b](https://github.com/MattJColes/lgtmaybe/commit/537a06b2f30976b5a5c00199c31e9b933a71c749))

## [4.13.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.13.1...lgtmaybe-v4.13.2) (2026-12-28)


### Documentation

* simplify first reviews and organise guides by task ([#1136](https://github.com/MattJColes/lgtmaybe/issues/1136)) ([be5837f](https://github.com/MattJColes/lgtmaybe/commit/be5837f5d4e04955535c4236c1d43e393a096741))

## [4.13.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.13.0...lgtmaybe-v4.13.1) (2026-12-28)


### Dependencies

* bump the python-dependencies group with 7 updates ([#1133](https://github.com/MattJColes/lgtmaybe/issues/1133)) ([3b51673](https://github.com/MattJColes/lgtmaybe/commit/3b516734e5cda81b78765869bca3bb3d0af75bfd))

## [4.13.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.12.0...lgtmaybe-v4.13.0) (2026-12-27)


### Features

* **spec:** read linked issues in the default spec lens ([#1124](https://github.com/MattJColes/lgtmaybe/issues/1124)) ([babe809](https://github.com/MattJColes/lgtmaybe/commit/babe80913c9994f46b08e3c18ab9ab85e4dd9f59)), refs [#1121](https://github.com/MattJColes/lgtmaybe/issues/1121)


### Bug Fixes

* **spec:** keep opening lines of oversized deferred sections ([#1130](https://github.com/MattJColes/lgtmaybe/issues/1130)) ([6819995](https://github.com/MattJColes/lgtmaybe/commit/681999582605835bc4674b8038f42b8d99061cc1))
* **spec:** preserve deferred scope and cap issue-only findings at medium ([#1129](https://github.com/MattJColes/lgtmaybe/issues/1129)) ([f4c6c61](https://github.com/MattJColes/lgtmaybe/commit/f4c6c61e2b85fefdb08382442f4027043c60b862))
* **spec:** preserve explicit deferrals under custom headings ([#1131](https://github.com/MattJColes/lgtmaybe/issues/1131)) ([fd0e861](https://github.com/MattJColes/lgtmaybe/commit/fd0e8615b62e95b3581f8d8eaaabd37ff26c9075))
* **spec:** retain closing acceptance criteria in long linked issues ([#1132](https://github.com/MattJColes/lgtmaybe/issues/1132)) ([591a12c](https://github.com/MattJColes/lgtmaybe/commit/591a12cfc190cf655f1b56ca6c48ccab9e1d541d))


### Documentation

* add Muse Glimmer 1.5 and lgtmaybe 4.12.0 local results to the model guide ([#1125](https://github.com/MattJColes/lgtmaybe/issues/1125)) ([3a31c63](https://github.com/MattJColes/lgtmaybe/commit/3a31c63c9be3c5891dcbb3a3f53ceb10e9f0a57d))
* recommend DeepSeek v4.1 Flash for small PRs only ([#1128](https://github.com/MattJColes/lgtmaybe/issues/1128)) ([2884471](https://github.com/MattJColes/lgtmaybe/commit/2884471013de4fe43b112aebc52a14376cd34672))
* simplify the model guide and remove a private computer name ([#1127](https://github.com/MattJColes/lgtmaybe/issues/1127)) ([d66bf54](https://github.com/MattJColes/lgtmaybe/commit/d66bf5434d35407dacb55ffa06f6726d304a0a05))

## [4.12.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.11.0...lgtmaybe-v4.12.0) (2026-12-23)


### Features

* **engine:** opt in to a larger retry before reducing thinking ([#1120](https://github.com/MattJColes/lgtmaybe/issues/1120)) ([1c7d017](https://github.com/MattJColes/lgtmaybe/commit/1c7d017de76e9632b8e737c1ec82b6096b72e29e))
* **provider:** accept max reasoning effort ([#1118](https://github.com/MattJColes/lgtmaybe/issues/1118)) ([c8dbe35](https://github.com/MattJColes/lgtmaybe/commit/c8dbe3557fe792ec6b4145a643e218e96db0aa6f))


### Bug Fixes

* **reflect:** find a common method name in its own class ([#1114](https://github.com/MattJColes/lgtmaybe/issues/1114)) ([2c9e748](https://github.com/MattJColes/lgtmaybe/commit/2c9e748bc3a1903652629d9271749105d744a8ad))

## [4.11.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.10.0...lgtmaybe-v4.11.0) (2026-12-23)


### Features

* **config:** choose the model for High Impact Areas ([#1117](https://github.com/MattJColes/lgtmaybe/issues/1117)) ([05d4844](https://github.com/MattJColes/lgtmaybe/commit/05d4844183a84ac02290a23a7d9d152375322d1c))


### Bug Fixes

* **local:** read requested files from the reviewed commit ([#1112](https://github.com/MattJColes/lgtmaybe/issues/1112)) ([bcf80eb](https://github.com/MattJColes/lgtmaybe/commit/bcf80ebb69b98da51da4f439a1a759b71695df2a))


### Performance Improvements

* **cli:** scan risk once with shadow checks ([#1110](https://github.com/MattJColes/lgtmaybe/issues/1110)) ([cd02024](https://github.com/MattJColes/lgtmaybe/commit/cd020248744c33024bbfe164895db8ae4da3b234))

## [4.10.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.9.3...lgtmaybe-v4.10.0) (2026-12-22)


### Features

* **evals:** list correctness findings the broad filter removed ([#1102](https://github.com/MattJColes/lgtmaybe/issues/1102)) ([5f17e5b](https://github.com/MattJColes/lgtmaybe/commit/5f17e5bd9f7cf1314d9057fb87d70e93e5046603))


### Bug Fixes

* **cli:** strip control characters from terminal output ([#1075](https://github.com/MattJColes/lgtmaybe/issues/1075)) ([6370c4d](https://github.com/MattJColes/lgtmaybe/commit/6370c4d71389f8ef217012f2f790220c7cfd2415))
* **comment:** keep hidden markers out of quoted file names ([#1059](https://github.com/MattJColes/lgtmaybe/issues/1059)) ([0493de2](https://github.com/MattJColes/lgtmaybe/commit/0493de2b9d1b5e0db5be1a11c0327c5d6c44695b))
* **comment:** read watermarks stamped with a SHA-256 commit ID ([#1095](https://github.com/MattJColes/lgtmaybe/issues/1095)) ([5949785](https://github.com/MattJColes/lgtmaybe/commit/59497854706ce055cf855afabedbf0009f662309))
* **compress:** count tokens in bounded pieces ([#1077](https://github.com/MattJColes/lgtmaybe/issues/1077)) ([7337e3e](https://github.com/MattJColes/lgtmaybe/commit/7337e3e7e0e2efdf0bffc09694932b941acd5356))
* **config:** do not send local API keys to a repository api_base ([#1063](https://github.com/MattJColes/lgtmaybe/issues/1063)) ([3150a9d](https://github.com/MattJColes/lgtmaybe/commit/3150a9db007be5199fba32b35e36b584ab3a75e6))
* **diff:** read git-quoted file names from the patch header only ([#1083](https://github.com/MattJColes/lgtmaybe/issues/1083)) ([961b55e](https://github.com/MattJColes/lgtmaybe/commit/961b55e401122a29ad2e0141827067b801a96964))
* **docker:** seed a real OSV database and report failed scans ([#1093](https://github.com/MattJColes/lgtmaybe/issues/1093)) ([43e15ea](https://github.com/MattJColes/lgtmaybe/commit/43e15ea496c589db6a74b34c36d6ea99aaf0070b))
* **engine:** name source files the diff shows only as binary ([#1069](https://github.com/MattJColes/lgtmaybe/issues/1069)) ([c69816a](https://github.com/MattJColes/lgtmaybe/commit/c69816adc67f345a362d79339a364efbfad7523d))
* **engine:** pad each request when the whole pull request has no room ([#1104](https://github.com/MattJColes/lgtmaybe/issues/1104)) ([77ac0f8](https://github.com/MattJColes/lgtmaybe/commit/77ac0f8ae83523cb9d9fdbf3a107648ba3c45301))
* **engine:** send a requested definition the hunks leave out ([#1100](https://github.com/MattJColes/lgtmaybe/issues/1100)) ([8d8d85a](https://github.com/MattJColes/lgtmaybe/commit/8d8d85a0299b6e4489d3cd1a59c7550466392b24))
* **forge:** bind the reviewed diff to the head it stamps ([#1071](https://github.com/MattJColes/lgtmaybe/issues/1071)) ([568ca66](https://github.com/MattJColes/lgtmaybe/commit/568ca66e761ac5c61b750aee4ed5b9ea828116d0))
* **forge:** refuse dot segments in fetched file paths ([#1085](https://github.com/MattJColes/lgtmaybe/issues/1085)) ([646e130](https://github.com/MattJColes/lgtmaybe/commit/646e130ecb66843f8606076d4a41cd07d6062899))
* **gitea:** pin review diffs to the captured commits ([#1108](https://github.com/MattJColes/lgtmaybe/issues/1108)) ([10cffee](https://github.com/MattJColes/lgtmaybe/commit/10cffee5570fc99da7bf20f16660f565b45d91bb))
* **github:** bind review diffs to the captured base and head ([#1106](https://github.com/MattJColes/lgtmaybe/issues/1106)) ([9ee51c0](https://github.com/MattJColes/lgtmaybe/commit/9ee51c0d542fd898a15a4382bd072b20d5604a62))
* **gitlab:** review a verified merge request diff version ([#1107](https://github.com/MattJColes/lgtmaybe/issues/1107)) ([213893d](https://github.com/MattJColes/lgtmaybe/commit/213893d4ba933f43e3cd0b8889ff6b4c9d7b8b40))
* **local:** keep a lone carriage return out of the diff structure ([#1087](https://github.com/MattJColes/lgtmaybe/issues/1087)) ([aaa411b](https://github.com/MattJColes/lgtmaybe/commit/aaa411b9a6aa82cd45e51f0ec512b0e4c8330736))
* **local:** keep ignored files out of review prompts ([#1089](https://github.com/MattJColes/lgtmaybe/issues/1089)) ([27ae3ed](https://github.com/MattJColes/lgtmaybe/commit/27ae3ed3eb40d8d715a73dcab17bca67b5a7ad81))
* **redact:** match only real PEM header values ([#1065](https://github.com/MattJColes/lgtmaybe/issues/1065)) ([cd6010c](https://github.com/MattJColes/lgtmaybe/commit/cd6010cdf4a86227cdaa71c56232045097bd0933))
* **redact:** match unquoted passwords in linear time ([#1067](https://github.com/MattJColes/lgtmaybe/issues/1067)) ([7254d38](https://github.com/MattJColes/lgtmaybe/commit/7254d3802607a6f542226c30e646bace7684bdf0))
* **redact:** never redact the next file header ([#1091](https://github.com/MattJColes/lgtmaybe/issues/1091)) ([c347251](https://github.com/MattJColes/lgtmaybe/commit/c34725179d701ea95d49b82ccee3be25bfa20b3b))
* **reflect:** find a function the pull request adds in a sibling module ([#1098](https://github.com/MattJColes/lgtmaybe/issues/1098)) ([c0f64c8](https://github.com/MattJColes/lgtmaybe/commit/c0f64c87c0402b5a63f4156c0b41f365a2afa7e9))
* **review:** fail the fail_on check when the review is incomplete ([#1073](https://github.com/MattJColes/lgtmaybe/issues/1073)) ([1599800](https://github.com/MattJColes/lgtmaybe/commit/159980063dd1219000010684e76a1dc6d1f12b89))
* **review:** judge fail_on against the whole pull request ([#1081](https://github.com/MattJColes/lgtmaybe/issues/1081)) ([72c1c7b](https://github.com/MattJColes/lgtmaybe/commit/72c1c7b34110add9ecad3f8f8d5a5e066ecce229))
* **static-analysis:** run analysers with an empty home directory ([#1061](https://github.com/MattJColes/lgtmaybe/issues/1061)) ([6b17984](https://github.com/MattJColes/lgtmaybe/commit/6b179843c384e070102d6232d60474b4d2f2d042))


### Dependencies

* bump cryptography from 48.0.0 to 50.0.0 ([#1053](https://github.com/MattJColes/lgtmaybe/issues/1053)) ([6f213e1](https://github.com/MattJColes/lgtmaybe/commit/6f213e12842b42d1f0a4e4d4a1aa4d16004711a5))


### Documentation

* recommend high reasoning effort for local large-diff reviews ([d79a3d1](https://github.com/MattJColes/lgtmaybe/commit/d79a3d1a8bfbac1f1c5d6acb0c7bb3db0fc935b4))
* recommend high reasoning effort for local large-diff reviews ([d1cb8ef](https://github.com/MattJColes/lgtmaybe/commit/d1cb8ef85e1c3f00e74fb0558428f971ffc771d7))
* shorten local effort guidance and refresh llms-full ([#1105](https://github.com/MattJColes/lgtmaybe/issues/1105)) ([fb4bdbf](https://github.com/MattJColes/lgtmaybe/commit/fb4bdbf5643da60625f83595376b6c2848f9b97e))

## [4.9.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.9.2...lgtmaybe-v4.9.3) (2026-12-22)


### Dependencies

* bump pyasn1 from 0.6.3 to 0.6.5 ([#1050](https://github.com/MattJColes/lgtmaybe/issues/1050)) ([7d3f008](https://github.com/MattJColes/lgtmaybe/commit/7d3f0089be7d0cbdcfd56a4f6c847cf04171dbf3))

## [4.9.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.9.1...lgtmaybe-v4.9.2) (2026-12-22)


### Bug Fixes

* **reflect:** keep flagged lines and whole test files on a recheck ([#1049](https://github.com/MattJColes/lgtmaybe/issues/1049)) ([d2aae63](https://github.com/MattJColes/lgtmaybe/commit/d2aae6359389368128929632f4924abdec749ada)), refs [#1042](https://github.com/MattJColes/lgtmaybe/issues/1042)
* **reflect:** show the fetched code on a deferral recheck ([#1046](https://github.com/MattJColes/lgtmaybe/issues/1046)) ([8148509](https://github.com/MattJColes/lgtmaybe/commit/8148509ebba7424a7727122656f416accfce499d))


### Documentation

* refresh Marketplace screenshots and review examples ([#1047](https://github.com/MattJColes/lgtmaybe/issues/1047)) ([afe0d41](https://github.com/MattJColes/lgtmaybe/commit/afe0d41ebdcfc63e7570d07e1f598d2148ae0b70))

## [4.9.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.9.0...lgtmaybe-v4.9.1) (2026-12-22)


### Bug Fixes

* **engine:** cap new members across containers in diff order ([#1040](https://github.com/MattJColes/lgtmaybe/issues/1040)) ([78503de](https://github.com/MattJColes/lgtmaybe/commit/78503de9d740a73b3ffe3fc8b5c7c5957833f8a6))
* **reflect:** read quoted verdict flags and isolate malformed rows ([#1041](https://github.com/MattJColes/lgtmaybe/issues/1041)) ([e6efbae](https://github.com/MattJColes/lgtmaybe/commit/e6efbae898d529dd76234adc8f2ca98782d4975d))

## [4.9.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.8.1...lgtmaybe-v4.9.0) (2026-12-21)


### Features

* flag tests the diff weakens, skips or deletes ([#1037](https://github.com/MattJColes/lgtmaybe/issues/1037)) ([f82d267](https://github.com/MattJColes/lgtmaybe/commit/f82d26750d6efa25a8633dfeda958f470fdbb02a)), refs [#1035](https://github.com/MattJColes/lgtmaybe/issues/1035)
* oasdiff and buf contract diff analysers for the api-design lens ([#1038](https://github.com/MattJColes/lgtmaybe/issues/1038)) ([8447cce](https://github.com/MattJColes/lgtmaybe/commit/8447cce8886eac6547e96d114bb282676dfd3fe2))


### Dependencies

* bump the python-dependencies group with 11 updates ([#1031](https://github.com/MattJColes/lgtmaybe/issues/1031)) ([abaadeb](https://github.com/MattJColes/lgtmaybe/commit/abaadeb20fc5c9b7402ec7dc70da34d6fc4d6335))


### Documentation

* add lgtmaybe 4.8.1 benchmark results to the model guide ([#1034](https://github.com/MattJColes/lgtmaybe/issues/1034)) ([521b46f](https://github.com/MattJColes/lgtmaybe/commit/521b46f4498b18bc68cef68e22bd5a52ed94e652))
* recommend Haiku 5.5 as the cost-efficient review model ([#1033](https://github.com/MattJColes/lgtmaybe/issues/1033)) ([0a6e21a](https://github.com/MattJColes/lgtmaybe/commit/0a6e21aea202997f1a208ed309dd100dd728bd14))

## [4.8.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.8.0...lgtmaybe-v4.8.1) (2026-12-20)


### Documentation

* recommend Sonnet for everyday reviews and Gemini for maximum recall ([#1028](https://github.com/MattJColes/lgtmaybe/issues/1028)) ([f822d51](https://github.com/MattJColes/lgtmaybe/commit/f822d51bb5b8420487121ec3c887b729b0ab8c37))

## [4.8.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.7.1...lgtmaybe-v4.8.0) (2026-12-20)


### Features

* **homebrew:** include the MCP server and verify initialization ([#1026](https://github.com/MattJColes/lgtmaybe/issues/1026)) ([458a944](https://github.com/MattJColes/lgtmaybe/commit/458a944796d4be361a36e97f474e403d72a5072a))

## [4.7.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.7.0...lgtmaybe-v4.7.1) (2026-12-20)


### Bug Fixes

* **review:** validate Python and Go edits and keep test suggestions in test files ([#1024](https://github.com/MattJColes/lgtmaybe/issues/1024)) ([06d5994](https://github.com/MattJColes/lgtmaybe/commit/06d59947b35fa3aa9fa9e0048cc4a2c4dc383f3b))

## [4.7.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.6.0...lgtmaybe-v4.7.0) (2026-12-20)


### Features

* **review:** confirm duplicate findings across ordinary review lenses ([#1023](https://github.com/MattJColes/lgtmaybe/issues/1023)) ([34741bc](https://github.com/MattJColes/lgtmaybe/commit/34741bc1beded86c53c1d79bc5824d4bfcdfbe3f))
* **review:** preserve shadow excerpts when retrying omitted callers ([#1020](https://github.com/MattJColes/lgtmaybe/issues/1020)) ([6150c20](https://github.com/MattJColes/lgtmaybe/commit/6150c2036b92b49b7ad613a121eb6ee7adffb82b))
* **review:** rank shadow files by changed function specificity ([#1017](https://github.com/MattJColes/lgtmaybe/issues/1017)) ([2c4cae6](https://github.com/MattJColes/lgtmaybe/commit/2c4cae699a45b2f084b037f2b23859718dd3ecb3))
* **review:** trace focused implementation proposals and verification outcomes ([#1021](https://github.com/MattJColes/lgtmaybe/issues/1021)) ([3d8e784](https://github.com/MattJColes/lgtmaybe/commit/3d8e784c5b258f8b710087bfb60f1903a89c6c9b))
* **review:** weight added helper calls by rarity in shadow file ranking ([#1018](https://github.com/MattJColes/lgtmaybe/issues/1018)) ([ce21569](https://github.com/MattJColes/lgtmaybe/commit/ce21569461994db0ab09920b1287536a106aa8b8))


### Bug Fixes

* **review:** resolve extensionless module requests and nested method names ([#1022](https://github.com/MattJColes/lgtmaybe/issues/1022)) ([594b67d](https://github.com/MattJColes/lgtmaybe/commit/594b67df536db9f2611f89ed1c758b64fc830bd5))

## [4.6.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.5.0...lgtmaybe-v4.6.0) (2026-12-19)


### Features

* **review:** fill spare shadow context with later excerpts ([#1013](https://github.com/MattJColes/lgtmaybe/issues/1013)) ([a387aeb](https://github.com/MattJColes/lgtmaybe/commit/a387aebd33c4fbc15aa5a7712ac9bbdcc100384e))
* **review:** follow bounded data relationships in shadow excerpts ([#1015](https://github.com/MattJColes/lgtmaybe/issues/1015)) ([f90294b](https://github.com/MattJColes/lgtmaybe/commit/f90294b1cf0e4997af0d7af0aefce752242c4bf3))
* **review:** reclaim expanded diff lines in shadow context ([#1014](https://github.com/MattJColes/lgtmaybe/issues/1014)) ([82cef67](https://github.com/MattJColes/lgtmaybe/commit/82cef67857d8c7eb5a5fcb74523b77cae68eeab3))
* **review:** retrieve bounded source excerpts for a local shadow check ([#1010](https://github.com/MattJColes/lgtmaybe/issues/1010)) ([969a602](https://github.com/MattJColes/lgtmaybe/commit/969a602ec77c301f694c015ecf3019d1ef0bf689))
* **review:** select operation-centered shadow context across edits ([#1012](https://github.com/MattJColes/lgtmaybe/issues/1012)) ([0613ed4](https://github.com/MattJColes/lgtmaybe/commit/0613ed485358fe73679d03ee2c3da75055ed0f7b))


### Bug Fixes

* suppress contradicted shell quoting findings and identical suggestions ([#1016](https://github.com/MattJColes/lgtmaybe/issues/1016)) ([906783c](https://github.com/MattJColes/lgtmaybe/commit/906783c1d798f3b0ee61c36e9e7da44f9cd0acba))

## [4.5.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.4.0...lgtmaybe-v4.5.0) (2026-12-19)


### Features

* **review:** compare code reports across files in the private trace ([3f028de](https://github.com/MattJColes/lgtmaybe/commit/3f028de45a31869829b6c7716b9a73a0b90f7eb2))
* **review:** compare code reports across files in the private trace ([45cc37a](https://github.com/MattJColes/lgtmaybe/commit/45cc37a620de0d8246e0ffd69c57517817ba17ab))
* **review:** identify redundant documentation reports in shadow ([0bc0bba](https://github.com/MattJColes/lgtmaybe/commit/0bc0bbafdc90e3f4f6ee91f587af8028d083cee5))
* **review:** identify redundant documentation reports in shadow ([057acb7](https://github.com/MattJColes/lgtmaybe/commit/057acb74613f650aa51f62419e4f8926d2a2eee3))
* **review:** project optional test and documentation suggestions privately ([e5e217a](https://github.com/MattJColes/lgtmaybe/commit/e5e217a122544c861eb2f70f263b7666f5dffb2b))
* **review:** project optional test and documentation suggestions privately ([ffa8e09](https://github.com/MattJColes/lgtmaybe/commit/ffa8e090fe379301522ed5df7902e7eecc3d99e0))


### Bug Fixes

* check local JavaScript imports and documentation against the diff ([#1008](https://github.com/MattJColes/lgtmaybe/issues/1008)) ([6b330a0](https://github.com/MattJColes/lgtmaybe/commit/6b330a0ab9977b02106695b687d49b5f244f1942))
* **review:** require one invocation to prove repeated shadow scans ([#1003](https://github.com/MattJColes/lgtmaybe/issues/1003)) ([d070f85](https://github.com/MattJColes/lgtmaybe/commit/d070f85e98da00bec4e70ef94b20e7e089d10101))
* **review:** verify currency scaling and suppress duplicate cross-file findings ([bc8508f](https://github.com/MattJColes/lgtmaybe/commit/bc8508fb5e122d148a6cd4d1bbf1e813111a08df))
* **review:** verify currency scaling and suppress duplicate cross-file findings ([0155e5d](https://github.com/MattJColes/lgtmaybe/commit/0155e5d2a9ab516af310773fa540518e20f04112))

## [4.4.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.3.0...lgtmaybe-v4.4.0) (2026-12-19)


### Features

* **review:** suppress duplicate shadow additions across review checks ([8b54641](https://github.com/MattJColes/lgtmaybe/commit/8b54641cc61e4202e08984158a62a363c06edaf8))
* **review:** verify cross-file findings on large Python changes ([c667697](https://github.com/MattJColes/lgtmaybe/commit/c6676975748af9c562107dc8c6b4c9adbe9b685e))
* **review:** verify cross-file findings on large Python changes ([c863f87](https://github.com/MattJColes/lgtmaybe/commit/c863f8730d5e780cd4c07f95e50b121c5d57d1b5))
* **review:** verify repeated scan evidence and work counts in shadow ([ea3c0dc](https://github.com/MattJColes/lgtmaybe/commit/ea3c0dcac16daf44aff88f96d90d2f391d082d0c))
* **review:** verify shadow loop scans from confidence eight ([#1000](https://github.com/MattJColes/lgtmaybe/issues/1000)) ([7130be6](https://github.com/MattJColes/lgtmaybe/commit/7130be63bdac160104bf084bf4753b7641a7d1d6))
* **review:** verify stale writes before dropping broad shadow findings ([a36901a](https://github.com/MattJColes/lgtmaybe/commit/a36901a7610e0534c2bcc47aaed5bb5cbcea490e))


### Bug Fixes

* **review:** withhold unsafe JavaScript extrema suggestions on large arrays ([#1002](https://github.com/MattJColes/lgtmaybe/issues/1002)) ([dbf0436](https://github.com/MattJColes/lgtmaybe/commit/dbf04362dfbeef6c9911868cdc688d05aeb3aa9f))

## [4.3.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.2.1...lgtmaybe-v4.3.0) (2026-12-19)


### Features

* **cli:** trace benchmark candidates and reflection verdicts in JSONL ([#985](https://github.com/MattJColes/lgtmaybe/issues/985)) ([1ec48b0](https://github.com/MattJColes/lgtmaybe/commit/1ec48b09991bbde2a3991e8a403a2ffff17afd63))
* **review:** classify test and documentation suggestions in local audit traces ([#989](https://github.com/MattJColes/lgtmaybe/issues/989)) ([a6310ed](https://github.com/MattJColes/lgtmaybe/commit/a6310edbb6e350265e5dabbbf2b62502f7bf1eb7))
* **review:** shadow-check event order across grouping and selection ([#993](https://github.com/MattJColes/lgtmaybe/issues/993)) ([d13d905](https://github.com/MattJColes/lgtmaybe/commit/d13d9057dab2b6c15f57467cef230ff11e547037))
* **review:** shadow-check repeated scans behind loop calls ([#994](https://github.com/MattJColes/lgtmaybe/issues/994)) ([d689a64](https://github.com/MattJColes/lgtmaybe/commit/d689a64c140497eadb49257145dd96b76790d372))
* **review:** shadow-check stale edit versions in local audit traces ([#992](https://github.com/MattJColes/lgtmaybe/issues/992)) ([afe48b3](https://github.com/MattJColes/lgtmaybe/commit/afe48b33beb2f3510e8cf192eb8fda7aa63d5866))
* **review:** verify conflicting outputs before dropping broad correctness findings ([#986](https://github.com/MattJColes/lgtmaybe/issues/986)) ([1cc3ccc](https://github.com/MattJColes/lgtmaybe/commit/1cc3cccae843974d5edf7b43d244a8c89f3a1f78))


### Bug Fixes

* **engine:** discover OpenSpec in changed packages ([#984](https://github.com/MattJColes/lgtmaybe/issues/984)) ([543d450](https://github.com/MattJColes/lgtmaybe/commit/543d450e16f2a557bfcef6522a7e308df9352c4e))
* **engine:** recover defect anchors from a uniquely matching sibling file ([#987](https://github.com/MattJColes/lgtmaybe/issues/987)) ([652a143](https://github.com/MattJColes/lgtmaybe/commit/652a143520bf826fbe86000c7a188c4d4d187b0e))
* preserve test coverage findings on large changes ([#982](https://github.com/MattJColes/lgtmaybe/issues/982)) ([60e42a4](https://github.com/MattJColes/lgtmaybe/commit/60e42a4ed04ce77a187e91d02df50dc59bed97bb))
* **review:** distinguish JavaScript sort ownership and guard inline edits ([#995](https://github.com/MattJColes/lgtmaybe/issues/995)) ([fbf44be](https://github.com/MattJColes/lgtmaybe/commit/fbf44be92271106c1d39f08fe3176b70179f89a4))
* **review:** keep local simplifications within the public contract ([#983](https://github.com/MattJColes/lgtmaybe/issues/983)) ([09d041f](https://github.com/MattJColes/lgtmaybe/commit/09d041f26f74a525fa6f12bbffd1edca3520baaa))
* **review:** retain relevant evidence across reflection rechecks ([#990](https://github.com/MattJColes/lgtmaybe/issues/990)) ([59b9b50](https://github.com/MattJColes/lgtmaybe/commit/59b9b506a385784969c2492b7d189ec66139bcca))


### Documentation

* configure and verify MCP reviews in ZCode, Oh My Pi and Codex ([6736f48](https://github.com/MattJColes/lgtmaybe/commit/6736f48a4c98b90fa0dc2a55c275bfe4cae8ed05))
* refresh lgtmaybe artwork and logos alongside feature-complete ([#979](https://github.com/MattJColes/lgtmaybe/issues/979)) ([fde8a85](https://github.com/MattJColes/lgtmaybe/commit/fde8a85d0e1c01280fd35bebed01c166c5522eb9))

## [4.2.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.2.0...lgtmaybe-v4.2.1) (2026-12-19)


### Bug Fixes

* **mcp:** explain the confidence scale in review results ([#978](https://github.com/MattJColes/lgtmaybe/issues/978)) ([1707193](https://github.com/MattJColes/lgtmaybe/commit/170719339b3fa69859a8ee89f87cc91940f15625))


### Documentation

* archive completed proposals and scope OpenSpec use ([#976](https://github.com/MattJColes/lgtmaybe/issues/976)) ([d468d03](https://github.com/MattJColes/lgtmaybe/commit/d468d03d3f386ee3d600cfba2078d6b300d213e5))
* compare lgtmaybe with four other PR reviewers ([#975](https://github.com/MattJColes/lgtmaybe/issues/975)) ([c495fe1](https://github.com/MattJColes/lgtmaybe/commit/c495fe1873e260e3911c7ca56aae53c8173152fd))

## [4.2.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.1.2...lgtmaybe-v4.2.0) (2026-12-18)


### Features

* **engine:** check test assertions against specs and discover related tests by default ([#973](https://github.com/MattJColes/lgtmaybe/issues/973)) ([b2f609d](https://github.com/MattJColes/lgtmaybe/commit/b2f609df072018215e7b0017a6b3d0045d0514d8))

## [4.1.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.1.1...lgtmaybe-v4.1.2) (2026-12-18)


### Bug Fixes

* **engine:** count literal tokenizer markers as ordinary text ([#964](https://github.com/MattJColes/lgtmaybe/issues/964)) ([f927df2](https://github.com/MattJColes/lgtmaybe/commit/f927df2019fe249a04c3f17eac9bdf84e8eb6634))
* **engine:** restore indented JSON in review examples and reflection ([#972](https://github.com/MattJColes/lgtmaybe/issues/972)) ([624430b](https://github.com/MattJColes/lgtmaybe/commit/624430b3ecf456aa26139fdbf06e0bb19b365342))
* **gitlab:** preserve active discussions and completed summaries on follow-up ([#966](https://github.com/MattJColes/lgtmaybe/issues/966)) ([5afed06](https://github.com/MattJColes/lgtmaybe/commit/5afed06dab920d919f991616120686df715c40f6))
* **local:** reuse the verified base commit for git comparisons ([#965](https://github.com/MattJColes/lgtmaybe/issues/965)) ([a0fa417](https://github.com/MattJColes/lgtmaybe/commit/a0fa4172a4f747c4e8ccc74e2f74b79c592457ad))
* **provider:** skip fallback to the same resolved model ([#969](https://github.com/MattJColes/lgtmaybe/issues/969)) ([8c9b580](https://github.com/MattJColes/lgtmaybe/commit/8c9b580060a2f1fc1638f1f03fbe60e13250290a))


### Performance Improvements

* **engine:** compact JSON in review examples and reflection prompts ([#967](https://github.com/MattJColes/lgtmaybe/issues/967)) ([09de65e](https://github.com/MattJColes/lgtmaybe/commit/09de65e1fdd032e37824fa3f44e03e962c1a67a5))
* **engine:** reuse token counts while batching large diffs ([#968](https://github.com/MattJColes/lgtmaybe/issues/968)) ([8449f4d](https://github.com/MattJColes/lgtmaybe/commit/8449f4db68a623a0e2e5b0c89f95817877b01e24))
* **overview:** classify changed paths once for high impact areas ([#963](https://github.com/MattJColes/lgtmaybe/issues/963)) ([89ff108](https://github.com/MattJColes/lgtmaybe/commit/89ff108f78fe4cf41e096b9d9e9f4dee1070ea1a))


### Documentation

* add Swift Flash-Next results to the local model guide ([b837971](https://github.com/MattJColes/lgtmaybe/commit/b837971764a092842e106f11757cdcba170aa917))
* add Swift Flash-Next results to the local model guide ([522ee57](https://github.com/MattJColes/lgtmaybe/commit/522ee57c847948537257759c459e1d084c413f00))
* base the model guide on lgtmaybe 4.x results and costs ([#960](https://github.com/MattJColes/lgtmaybe/issues/960)) ([a84a91c](https://github.com/MattJColes/lgtmaybe/commit/a84a91c32712b58aad6300ba1be30275d9b9ddcf))

## [4.1.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.1.0...lgtmaybe-v4.1.1) (2026-12-15)


### Bug Fixes

* **engine:** show reflection the spec when it judges spec findings ([#959](https://github.com/MattJColes/lgtmaybe/issues/959)) ([ce775ee](https://github.com/MattJColes/lgtmaybe/commit/ce775ee0f32ce40e7977df1a3dc4ebc6ac5a2a3c))


### Documentation

* **agents:** define local versus cloud models ([#957](https://github.com/MattJColes/lgtmaybe/issues/957)) ([cc34a30](https://github.com/MattJColes/lgtmaybe/commit/cc34a3089c4f753e0be24af3c612c734486616ee))

## [4.1.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.0.1...lgtmaybe-v4.1.0) (2026-12-15)


### Features

* **engine:** drop broad findings and default min_confidence to 5 ([#955](https://github.com/MattJColes/lgtmaybe/issues/955)) ([5910d85](https://github.com/MattJColes/lgtmaybe/commit/5910d85c51e81bade97d342fc8d9cd353692b96f))

## [4.0.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v4.0.0...lgtmaybe-v4.0.1) (2026-12-15)


### Performance Improvements

* **gitea:** skip head reads for deleted files ([#953](https://github.com/MattJColes/lgtmaybe/issues/953)) ([f27741f](https://github.com/MattJColes/lgtmaybe/commit/f27741f0a7319cf4e5bbd99c02e6d74bff6a7690))

## [4.0.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.2.0...lgtmaybe-v4.0.0) (2026-12-15)


### ⚠ BREAKING CHANGES

* **engine:** `fast` now makes five calls per batch instead of four, and `architecture` in `categories` selects the lens again instead of being ignored with a warning. A custom lens with id `architecture` now fails validation as a collision with the built-in category.

### Features

* **engine:** add the feature-completeness lens ([#947](https://github.com/MattJColes/lgtmaybe/issues/947)) ([3a6d1ca](https://github.com/MattJColes/lgtmaybe/commit/3a6d1ca959b517ee052faf7b6bae324a50d41809))
* **engine:** restore a narrower architecture lens in the fast preset ([#941](https://github.com/MattJColes/lgtmaybe/issues/941)) ([af77568](https://github.com/MattJColes/lgtmaybe/commit/af77568de5c94f142c2e4f9c4505477191cefb1f))


### Performance Improvements

* **forge:** reuse head text for reviewable manifests ([#943](https://github.com/MattJColes/lgtmaybe/issues/943)) ([98e259f](https://github.com/MattJColes/lgtmaybe/commit/98e259f1ede8c98e4df10b223cbaff075bf0d5d9))
* **gitlab:** skip head reads for deleted files ([#944](https://github.com/MattJColes/lgtmaybe/issues/944)) ([b94f921](https://github.com/MattJColes/lgtmaybe/commit/b94f921a0bb2833181d6706eafe186d0a52b61f9))


### Documentation

* drop leftover mentions of the removed architecture lens ([#939](https://github.com/MattJColes/lgtmaybe/issues/939)) ([0c4a7dd](https://github.com/MattJColes/lgtmaybe/commit/0c4a7dd9ebfbccf9ee75d300397251cf1b1f8cc7))
* link feature-complete from the docs site footer ([#950](https://github.com/MattJColes/lgtmaybe/issues/950)) ([d42ef8a](https://github.com/MattJColes/lgtmaybe/commit/d42ef8a19d7a67ad719dd7267d0534eb4dc94d63))
* list feature-complete in the README distribution section ([#951](https://github.com/MattJColes/lgtmaybe/issues/951)) ([f2f20c7](https://github.com/MattJColes/lgtmaybe/commit/f2f20c751a78e26dbadd8708181dd5fbf296228f))
* **openspec:** archive the architecture lens changes ([#942](https://github.com/MattJColes/lgtmaybe/issues/942)) ([7468a13](https://github.com/MattJColes/lgtmaybe/commit/7468a13b7cc0f34dd4ad0f02257974752a637bc1))
* **openspec:** archive the feature-completeness lens change ([#948](https://github.com/MattJColes/lgtmaybe/issues/948)) ([876e72a](https://github.com/MattJColes/lgtmaybe/commit/876e72ad048ae25ad1950e5547db7edb3c2962f7))
* **openspec:** propose a conservative feature-completeness lens ([#937](https://github.com/MattJColes/lgtmaybe/issues/937)) ([40de9c4](https://github.com/MattJColes/lgtmaybe/commit/40de9c49436a413691a16c44dab4a97fc41739ee))
* **openspec:** propose restoring a lighter architecture lens ([#938](https://github.com/MattJColes/lgtmaybe/issues/938)) ([7ea37e9](https://github.com/MattJColes/lgtmaybe/commit/7ea37e94399bc1e373ac0ed098e8d1455bc831a0))
* reference feature-complete as a sister project ([#949](https://github.com/MattJColes/lgtmaybe/issues/949)) ([40f353e](https://github.com/MattJColes/lgtmaybe/commit/40f353ea4434fe80af9dda0160386ad0a90b753a))

## [3.2.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.9...lgtmaybe-v3.2.0) (2026-12-14)


### Features

* **engine:** declared co-change rules ([#917](https://github.com/MattJColes/lgtmaybe/issues/917)) ([d6f8870](https://github.com/MattJColes/lgtmaybe/commit/d6f88702afea89a83643b0413110c839d2d17c44))
* **engine:** discover related tests for the tests lens ([#919](https://github.com/MattJColes/lgtmaybe/issues/919)) ([3bc61a6](https://github.com/MattJColes/lgtmaybe/commit/3bc61a6d24e0e0334658eb9cb300b834bf447daa))
* **engine:** retrieval re-run reports only what the fetched code changes ([#921](https://github.com/MattJColes/lgtmaybe/issues/921)) ([4a75366](https://github.com/MattJColes/lgtmaybe/commit/4a75366311a183f2f174c29bf68c905a72a1017e))
* **engine:** send a symbol's definition, not its whole file ([#920](https://github.com/MattJColes/lgtmaybe/issues/920)) ([8e2ac89](https://github.com/MattJColes/lgtmaybe/commit/8e2ac89594c4f09b0594e39162bfc72c15588eb2))
* **engine:** send outlines for whole-file fetches in reflection ([#935](https://github.com/MattJColes/lgtmaybe/issues/935)) ([1905eac](https://github.com/MattJColes/lgtmaybe/commit/1905eac95b65979b549ec4c36ac984a49d6a9246))
* **prompt:** flag happy-path-only, smoke-only and bypass tests ([#916](https://github.com/MattJColes/lgtmaybe/issues/916)) ([15f528d](https://github.com/MattJColes/lgtmaybe/commit/15f528d660eaa7c778cd2064a578036a0ea66473))
* **providers:** use litellm's per-model prompt-cache minimum ([#929](https://github.com/MattJColes/lgtmaybe/issues/929)) ([0760b68](https://github.com/MattJColes/lgtmaybe/commit/0760b68527ea478b47b3ed6fe8ed7fc4aa7f67d7))
* **reflect:** ground the auditor on the code around each finding ([#923](https://github.com/MattJColes/lgtmaybe/issues/923)) ([08cdf1d](https://github.com/MattJColes/lgtmaybe/commit/08cdf1d04889bd9206a2eef1b080bd62fcb97c15))


### Bug Fixes

* **deps:** raise the litellm floor to 1.113.0 for Gemini 4 caching ([#927](https://github.com/MattJColes/lgtmaybe/issues/927)) ([fc53af5](https://github.com/MattJColes/lgtmaybe/commit/fc53af53d1fd42a9fc619c56c08e2946babc87b3))
* **engine:** keep partial-file coverage and decorator ownership in symbol slices ([#932](https://github.com/MattJColes/lgtmaybe/issues/932)) ([e5463ef](https://github.com/MattJColes/lgtmaybe/commit/e5463efff584f63095688ef9aa3ecb13aec58082))
* **providers:** keep schema enforcement when a route downgrades json_schema ([#928](https://github.com/MattJColes/lgtmaybe/issues/928)) ([8fc3cd5](https://github.com/MattJColes/lgtmaybe/commit/8fc3cd5232add7022031d1bca625b0b4d2eb1e8c))
* **reflect:** keep requested definitions when an excerpt shrinks ([#933](https://github.com/MattJColes/lgtmaybe/issues/933)) ([8f4ee09](https://github.com/MattJColes/lgtmaybe/commit/8f4ee090cd32de8002056372e1929daa096f1321))
* **reflect:** keep the finding line and answer deferrals the budget cannot meet ([#930](https://github.com/MattJColes/lgtmaybe/issues/930)) ([ebcfd49](https://github.com/MattJColes/lgtmaybe/commit/ebcfd4992379f8d3c327bc2a82bd1a601dc6e62c))


### Dependencies

* bump the python-dependencies group with 4 updates ([#915](https://github.com/MattJColes/lgtmaybe/issues/915)) ([ab0c0e2](https://github.com/MattJColes/lgtmaybe/commit/ab0c0e296819f42353a4f4939fe7b8f02f800c4c))


### Documentation

* explain allowing pull_request_target in public repos ([#925](https://github.com/MattJColes/lgtmaybe/issues/925)) ([925888f](https://github.com/MattJColes/lgtmaybe/commit/925888f6dfffd5017b2fad642561d48f6e978d71))
* record mid-review retrieval A/B results, keep it off by default ([#936](https://github.com/MattJColes/lgtmaybe/issues/936)) ([d41dda8](https://github.com/MattJColes/lgtmaybe/commit/d41dda86b28e40b305cae3d8f1dd794de9c1fdf0))

## [3.1.9](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.8...lgtmaybe-v3.1.9) (2026-12-13)


### Documentation

* add Qwen3.8, Inkling Small and Gemma 4 benchmark results ([#912](https://github.com/MattJColes/lgtmaybe/issues/912)) ([c83c7d6](https://github.com/MattJColes/lgtmaybe/commit/c83c7d68291083dec57f6bf46cb470f235da1a97))
* show one benchmark score per model instead of ranges ([#914](https://github.com/MattJColes/lgtmaybe/issues/914)) ([4820ff6](https://github.com/MattJColes/lgtmaybe/commit/4820ff6a55ab70fdeddd911f788145349b626674))

## [3.1.8](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.7...lgtmaybe-v3.1.8) (2026-12-12)


### Documentation

* add older Claude, GLM 5.4 and GPT-6.3 Astra results; recommend Swift with NVFP4 KV ([#910](https://github.com/MattJColes/lgtmaybe/issues/910)) ([12f975c](https://github.com/MattJColes/lgtmaybe/commit/12f975cf18b1a39be840c846ca86b378c3cee744))

## [3.1.7](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.6...lgtmaybe-v3.1.7) (2026-12-12)


### Documentation

* simplify local model guidance and drop the 48 GB GPU requirement ([#908](https://github.com/MattJColes/lgtmaybe/issues/908)) ([9d560be](https://github.com/MattJColes/lgtmaybe/commit/9d560bee59178769b57aea2e0dd9d28985b26594))

## [3.1.6](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.5...lgtmaybe-v3.1.6) (2026-12-12)


### Documentation

* add Swift-Qwen4-35B-A3B on Basalt to the model guide ([#906](https://github.com/MattJColes/lgtmaybe/issues/906)) ([84918ae](https://github.com/MattJColes/lgtmaybe/commit/84918aea313a71e82aa07538728f2b8dccabaf02))

## [3.1.5](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.4...lgtmaybe-v3.1.5) (2026-12-07)


### Bug Fixes

* update model guidance and the OpenRouter suggestion to lgtmaybe 3.x results ([#904](https://github.com/MattJColes/lgtmaybe/issues/904)) ([73faff6](https://github.com/MattJColes/lgtmaybe/commit/73faff6c7bd6f56ad3cfca5f243515c0c1080ee7))

## [3.1.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.3...lgtmaybe-v3.1.4) (2026-12-07)


### Bug Fixes

* **deps:** bump filelock to 4.3.3 for pip-audit ([#900](https://github.com/MattJColes/lgtmaybe/issues/900)) ([b1554d6](https://github.com/MattJColes/lgtmaybe/commit/b1554d65676e08ca67f0c91dddad7447be6e810a))
* **engine:** split a step-down whose answer outgrows the ceiling ([#903](https://github.com/MattJColes/lgtmaybe/issues/903)) ([93fd613](https://github.com/MattJColes/lgtmaybe/commit/93fd61378e7ebc5cb8758370d969052a0d5332b8))


### Dependencies

* bump the python-dependencies group with 5 updates ([#899](https://github.com/MattJColes/lgtmaybe/issues/899)) ([c672e8f](https://github.com/MattJColes/lgtmaybe/commit/c672e8fd9a754c28dbd633fc5f39b82cfc9c48cf))

## [3.1.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.2...lgtmaybe-v3.1.3) (2026-12-02)


### Bug Fixes

* **providers:** retry without temperature on Bedrock's refusal wording ([#897](https://github.com/MattJColes/lgtmaybe/issues/897)) ([807ead2](https://github.com/MattJColes/lgtmaybe/commit/807ead20333f5521a36d620c98089a754cfac045))

## [3.1.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.1...lgtmaybe-v3.1.2) (2026-11-30)


### Dependencies

* bump the python-dependencies group with 12 updates ([#896](https://github.com/MattJColes/lgtmaybe/issues/896)) ([b88125d](https://github.com/MattJColes/lgtmaybe/commit/b88125d8dd23dad83b9b637211ed083fd1ca5b3c))
* bump the python-dependencies group with 7 updates ([#894](https://github.com/MattJColes/lgtmaybe/issues/894)) ([6d3266a](https://github.com/MattJColes/lgtmaybe/commit/6d3266a1942b8d5291c30b6ff9093806bf454a68))

## [3.1.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.1.0...lgtmaybe-v3.1.1) (2026-11-16)


### Dependencies

* bump the python-dependencies group across 1 directory with 2 updates ([#892](https://github.com/MattJColes/lgtmaybe/issues/892)) ([6e7fe84](https://github.com/MattJColes/lgtmaybe/commit/6e7fe849f068e97b005986b0635cc505c7b92921))

## [3.1.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.0.1...lgtmaybe-v3.1.0) (2026-11-16)


### Features

* **cli:** include each finding's fingerprint in JSON and MCP output ([#884](https://github.com/MattJColes/lgtmaybe/issues/884)) ([7e11af9](https://github.com/MattJColes/lgtmaybe/commit/7e11af9c736237165fde65f0add1e08ef4265c9c))
* **cli:** print plain log lines in a terminal, keep JSON for CI ([#889](https://github.com/MattJColes/lgtmaybe/issues/889)) ([8c4e570](https://github.com/MattJColes/lgtmaybe/commit/8c4e570e165bb3caf845a790058ec36d606ce365))


### Bug Fixes

* **config:** reject out-of-range values in config set with a one-line error ([#882](https://github.com/MattJColes/lgtmaybe/issues/882)) ([0eef253](https://github.com/MattJColes/lgtmaybe/commit/0eef25330f5c9ffce1e5f8367adb3b2fa2a1e6d1))
* **config:** say where list and mapping keys go when config set cannot take them ([#888](https://github.com/MattJColes/lgtmaybe/issues/888)) ([73a19ef](https://github.com/MattJColes/lgtmaybe/commit/73a19ef29563211ec47113ddf7edbbb3646fa97a))
* **local:** name the ref and the fix when --base does not resolve ([#883](https://github.com/MattJColes/lgtmaybe/issues/883)) ([a9fdc72](https://github.com/MattJColes/lgtmaybe/commit/a9fdc7241602381e0aa27da353b60c3ab1d7de22))
* **providers:** follow litellm 1.109's moved effort resolver and token path ([#891](https://github.com/MattJColes/lgtmaybe/issues/891)) ([e7edf41](https://github.com/MattJColes/lgtmaybe/commit/e7edf4159e1cd4af8d3bb4c7e9e5278a77538824))


### Performance Improvements

* **engine:** stop per-line token counts evicting whole-patch counts ([#886](https://github.com/MattJColes/lgtmaybe/issues/886)) ([b174667](https://github.com/MattJColes/lgtmaybe/commit/b174667f37776019d4d366f203530a127de832c9))
* **github:** fetch commit subjects and manifests alongside the file contents ([#885](https://github.com/MattJColes/lgtmaybe/issues/885)) ([e4e43f3](https://github.com/MattJColes/lgtmaybe/commit/e4e43f3913c4d0ea6a620e10408d0d377021689f))

## [3.0.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v3.0.0...lgtmaybe-v3.0.1) (2026-11-08)


### Dependencies

* bump the python-dependencies group with 8 updates ([#880](https://github.com/MattJColes/lgtmaybe/issues/880)) ([fb95583](https://github.com/MattJColes/lgtmaybe/commit/fb95583a77cff6c3561c1c8d994af6770038a1b9))

## [3.0.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.5...lgtmaybe-v3.0.0) (2026-11-05)


### ⚠ BREAKING CHANGES

* **engine:** the `architecture` lens is gone. A gate that requires it in the hidden lenses marker must drop it.

### Features

* **engine:** remove the architecture lens and make silence the expected review outcome ([#877](https://github.com/MattJColes/lgtmaybe/issues/877)) ([2d63a77](https://github.com/MattJColes/lgtmaybe/commit/2d63a775991789412c2ed871ad5b9b0ee9ad79e5))

## [2.15.5](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.4...lgtmaybe-v2.15.5) (2026-11-02)


### Bug Fixes

* **docker:** bake tiktoken cl100k_base vocab into the image for air-gapped runs ([#876](https://github.com/MattJColes/lgtmaybe/issues/876)) ([03a8f4d](https://github.com/MattJColes/lgtmaybe/commit/03a8f4dd077c7f99ad32085f197a5a8e520d4a6b))
* **gitea:** read INPUT_MAX_FILES and fail loudly on config-file-only inputs ([#875](https://github.com/MattJColes/lgtmaybe/issues/875)) ([34eb852](https://github.com/MattJColes/lgtmaybe/commit/34eb8523f7d9c5dcaf640fe0a9c73fb011023589))


### Dependencies

* bump the python-dependencies group with 10 updates ([#873](https://github.com/MattJColes/lgtmaybe/issues/873)) ([9ded3b0](https://github.com/MattJColes/lgtmaybe/commit/9ded3b0b2b0d1f5b8fadc9c93236d8dd1582c1b7))

## [2.15.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.3...lgtmaybe-v2.15.4) (2026-10-28)


### Bug Fixes

* **windows:** rebuild PyInstaller launcher and gate releases on Defender ([#867](https://github.com/MattJColes/lgtmaybe/issues/867)) ([1c2262c](https://github.com/MattJColes/lgtmaybe/commit/1c2262c55de7b8de55743fe917afefaf34e8497a))


### Documentation

* refresh README artwork and brand assets ([#864](https://github.com/MattJColes/lgtmaybe/issues/864)) ([c39fd74](https://github.com/MattJColes/lgtmaybe/commit/c39fd74cf13055d5a9309b57f6b831a99c193f94))
* remove homepage banner permalink and extra spacing ([#869](https://github.com/MattJColes/lgtmaybe/issues/869)) ([f32f4d0](https://github.com/MattJColes/lgtmaybe/commit/f32f4d0260663150db689258a324a3bb2c329a36))
* use README banner on documentation homepage ([#866](https://github.com/MattJColes/lgtmaybe/issues/866)) ([5c9def2](https://github.com/MattJColes/lgtmaybe/commit/5c9def271f2a8ab203246e20132e4877f0afeedf))

## [2.15.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.2...lgtmaybe-v2.15.3) (2026-10-26)


### Dependencies

* bump the python-dependencies group (litellm held), certifi and filelock ([#863](https://github.com/MattJColes/lgtmaybe/issues/863)) ([79821b8](https://github.com/MattJColes/lgtmaybe/commit/79821b8042978f4379a493d80cb5b3217fd68336))
* bump the python-dependencies group with 6 updates ([#860](https://github.com/MattJColes/lgtmaybe/issues/860)) ([5eba362](https://github.com/MattJColes/lgtmaybe/commit/5eba362bb6f36055474848bfe087fa9b2a1a6b52))

## [2.15.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.1...lgtmaybe-v2.15.2) (2026-10-17)


### Bug Fixes

* **ci:** wait out PyPI index lag and winget token quota on release ([#857](https://github.com/MattJColes/lgtmaybe/issues/857)) ([140d197](https://github.com/MattJColes/lgtmaybe/commit/140d1976dc792dd3e80de0454a380dcde05bb17f))

## [2.15.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.15.0...lgtmaybe-v2.15.1) (2026-10-17)


### Bug Fixes

* **ci:** pin the tap checkout branch so it skips the REST API ([#855](https://github.com/MattJColes/lgtmaybe/issues/855)) ([8ff6b12](https://github.com/MattJColes/lgtmaybe/commit/8ff6b12a00e206cf9d74f55a5731a969ff9a4fe2))

## [2.15.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.14.0...lgtmaybe-v2.15.0) (2026-10-17)


### Features

* **gitea:** resolve fixed findings' comments on Gitea 1.26+ ([#826](https://github.com/MattJColes/lgtmaybe/issues/826)) ([b1c55a0](https://github.com/MattJColes/lgtmaybe/commit/b1c55a0fa0880e01998e71fe8ec2f4b3efba89bc))
* **provider:** review with a ChatGPT subscription ([#827](https://github.com/MattJColes/lgtmaybe/issues/827)) ([15e830c](https://github.com/MattJColes/lgtmaybe/commit/15e830c347075b04efebe28764a5f9dd54cb766e))


### Bug Fixes

* **forgejo:** read FORGEJO_ event names and stop own comments cancelling commands ([#841](https://github.com/MattJColes/lgtmaybe/issues/841)) ([7fea9b5](https://github.com/MattJColes/lgtmaybe/commit/7fea9b51d5200897afc8d123402031ed06cf431a))
* **gitea:** key resolved-comment dedupe on the comment's own author ([#828](https://github.com/MattJColes/lgtmaybe/issues/828)) ([2bb074b](https://github.com/MattJColes/lgtmaybe/commit/2bb074b2505fc74d46bcddac43ec141a99bebd5d))
* land the rest of the merged stack and the second review pass ([#820](https://github.com/MattJColes/lgtmaybe/issues/820)) ([5967587](https://github.com/MattJColes/lgtmaybe/commit/5967587674ebd3ecceab34afeb0c691b479a2551))


### Documentation

* fold stacked pull requests into the GitHub Action guide ([#829](https://github.com/MattJColes/lgtmaybe/issues/829)) ([ccac651](https://github.com/MattJColes/lgtmaybe/commit/ccac6516050b4c4ae6810566035eca92b4d174e3))
* move long design history from the largest modules into docs ([#854](https://github.com/MattJColes/lgtmaybe/issues/854)) ([39b51ae](https://github.com/MattJColes/lgtmaybe/commit/39b51aec0bbc7aa76cf3fb8ba005602e29e0bc73)), closes [#840](https://github.com/MattJColes/lgtmaybe/issues/840)
* turn the ollama guide into a run-locally guide for ollama, llama.cpp and vLLM ([#843](https://github.com/MattJColes/lgtmaybe/issues/843)) ([4709365](https://github.com/MattJColes/lgtmaybe/commit/4709365419dc5e3ae229663932dfbc162295747b))

## [2.14.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.13.0...lgtmaybe-v2.14.0) (2026-10-16)


### Features

* **forgejo:** keyless Bedrock, Azure and Vertex from a runner's OIDC token ([#823](https://github.com/MattJColes/lgtmaybe/issues/823)) ([75147cf](https://github.com/MattJColes/lgtmaybe/commit/75147cf610cd51732094e7f264e06be1880e4089))
* **forgejo:** review Forgejo pull requests from Forgejo Actions ([#822](https://github.com/MattJColes/lgtmaybe/issues/822)) ([a6d00b0](https://github.com/MattJColes/lgtmaybe/commit/a6d00b0fbd32c375c0841619ea1bbb94be2e02f0))
* review stacked pull requests ([#781](https://github.com/MattJColes/lgtmaybe/issues/781)) ([52af2f4](https://github.com/MattJColes/lgtmaybe/commit/52af2f421b02958b4c770058c9a6c2f72ad305cf))


### Bug Fixes

* **azure_devops:** count open finding threads in the PR context ([#793](https://github.com/MattJColes/lgtmaybe/issues/793)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **config:** reject a non-positive timeout at the config boundary ([#802](https://github.com/MattJColes/lgtmaybe/issues/802)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* disclose a temperature withheld under extended thinking ([#801](https://github.com/MattJColes/lgtmaybe/issues/801)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* **engine:** arbitrate opposed findings before the location merge ([#786](https://github.com/MattJColes/lgtmaybe/issues/786)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **engine:** budget the reflection audit diff to the input budget ([#797](https://github.com/MattJColes/lgtmaybe/issues/797)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **engine:** cap scan findings after diff scoping, not before ([#788](https://github.com/MattJColes/lgtmaybe/issues/788)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **engine:** keep scan findings on files triage or the cap dropped ([#789](https://github.com/MattJColes/lgtmaybe/issues/789)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **engine:** prefer the anchored finding when deduping a shared location ([#785](https://github.com/MattJColes/lgtmaybe/issues/785)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **engine:** rebuild the per-batch blocks for each split piece ([#799](https://github.com/MattJColes/lgtmaybe/issues/799)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* escape the describe fallback text before posting it ([#791](https://github.com/MattJColes/lgtmaybe/issues/791)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* escape the finding path rendered in body-section bullets ([#790](https://github.com/MattJColes/lgtmaybe/issues/790)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* fail fast on a response with no choices ([#800](https://github.com/MattJColes/lgtmaybe/issues/800)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* **github:** gate resolve-on-fix on a completed run ([#783](https://github.com/MattJColes/lgtmaybe/issues/783)) ([bd7aba4](https://github.com/MattJColes/lgtmaybe/commit/bd7aba4ff4941115c1d155f4272037d20d83320d)), closes [#747](https://github.com/MattJColes/lgtmaybe/issues/747)
* **github:** keep validated resolution inside the incremental scope ([#784](https://github.com/MattJColes/lgtmaybe/issues/784)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* **gitlab:** record a posted note in the run's notes cache ([#805](https://github.com/MattJColes/lgtmaybe/issues/805)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* keep a split piece's retry when a fallback model is configured ([#798](https://github.com/MattJColes/lgtmaybe/issues/798)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* read branch-mode head text from HEAD, not the working tree ([#795](https://github.com/MattJColes/lgtmaybe/issues/795)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* redact five secret shapes the pattern battery missed ([#792](https://github.com/MattJColes/lgtmaybe/issues/792)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* refuse a GitLab served under a sub-path on gitlab-ci ([#806](https://github.com/MattJColes/lgtmaybe/issues/806)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* require a self-note's formatting error to belong to the model's reply ([#804](https://github.com/MattJColes/lgtmaybe/issues/804)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* run slash commands only on created issue_comment events ([#807](https://github.com/MattJColes/lgtmaybe/issues/807)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* run the ast-grep subprocess on a scrubbed environment ([#808](https://github.com/MattJColes/lgtmaybe/issues/808)) ([b74c3e2](https://github.com/MattJColes/lgtmaybe/commit/b74c3e2de4bf24c2f03affbbf1238d41639f5cf9))
* **static-analysis:** anchor zizmor findings on the Primary location ([#787](https://github.com/MattJColes/lgtmaybe/issues/787)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))
* surface a hung local git as a ClickException ([#796](https://github.com/MattJColes/lgtmaybe/issues/796)) ([3cfc1e3](https://github.com/MattJColes/lgtmaybe/commit/3cfc1e3bbea31bab4724ff48d841fd2a6f64f69d))


### Documentation

* **openspec:** propose Forgejo Actions support ([#821](https://github.com/MattJColes/lgtmaybe/issues/821)) ([5d0b766](https://github.com/MattJColes/lgtmaybe/commit/5d0b7660e973081451291cd6d45b36009a225459))

## [2.13.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.12.0...lgtmaybe-v2.13.0) (2026-10-16)


### Features

* **engine:** add architecture review lens ([#734](https://github.com/MattJColes/lgtmaybe/issues/734)) ([111d3df](https://github.com/MattJColes/lgtmaybe/commit/111d3dfc38a9e311109c522601eea46b19602ce0))
* **engine:** arbitrate opposing findings and refresh ponytail lens for ponytail 5 ([#731](https://github.com/MattJColes/lgtmaybe/issues/731)) ([b2e5f8d](https://github.com/MattJColes/lgtmaybe/commit/b2e5f8d365c2b1bb5145fc296b56fccbe4cbd6cb))
* **engine:** write findings any engineer can act on ([#736](https://github.com/MattJColes/lgtmaybe/issues/736)) ([afa9f0d](https://github.com/MattJColes/lgtmaybe/commit/afa9f0d8dcc6f6f59397df1cda44c5aa03cd4b67))
* **static-analysis:** static analysis now runs on every review by default, and every tool's output is a hint the reviewing model checks rather than a posted finding. Turn it off with `static_analysis.enabled: false` or `--no-static-analysis`, or post a tool directly with `static_analysis.tool_mode` ([#779](https://github.com/MattJColes/lgtmaybe/issues/779)) ([5671ce8](https://github.com/MattJColes/lgtmaybe/commit/5671ce8d46c8444abef9b6eb65fc92895b86e7fe))


### Bug Fixes

* **action:** stop the review container before revoking its token ([#745](https://github.com/MattJColes/lgtmaybe/issues/745)) ([e15e373](https://github.com/MattJColes/lgtmaybe/commit/e15e373bf071591bf75727e030c2d88119ece60c))
* **comment:** drop em dashes from the text lgtmaybe posts ([#746](https://github.com/MattJColes/lgtmaybe/issues/746)) ([2fe41a4](https://github.com/MattJColes/lgtmaybe/commit/2fe41a48c0e6f727110a613f74a1f0b0bb1eda5b))
* **risk:** count *.jest.* files as tests, thanks [@kukielp](https://github.com/kukielp) ([#730](https://github.com/MattJColes/lgtmaybe/issues/730)) ([5e945a0](https://github.com/MattJColes/lgtmaybe/commit/5e945a0323c7bd8a4c89531ace6aacb8d8342930))


### Documentation

* add a glossary, a docs style guide and a readability gate ([#737](https://github.com/MattJColes/lgtmaybe/issues/737)) ([0dee3a0](https://github.com/MattJColes/lgtmaybe/commit/0dee3a044103e8357d9fabc3f5ee13222d2c2ff5))
* add a What's New list and a Changelog page to the docs site ([#732](https://github.com/MattJColes/lgtmaybe/issues/732)) ([43dc53d](https://github.com/MattJColes/lgtmaybe/commit/43dc53d64b5608a913126e1d07c0473d094c20d8))
* **agents:** cut AGENTS.md to the rules an agent acts on ([#742](https://github.com/MattJColes/lgtmaybe/issues/742)) ([f197899](https://github.com/MattJColes/lgtmaybe/commit/f1978996a7417ee28965366cfc8ecdeced7020a6))
* drop lines about how the docs are built ([#738](https://github.com/MattJColes/lgtmaybe/issues/738)) ([e500665](https://github.com/MattJColes/lgtmaybe/commit/e5006656bc9b5d1c14e2082d7fe3b316135d61e6))
* rename CLAUDE.md to AGENTS.md ([#739](https://github.com/MattJColes/lgtmaybe/issues/739)) ([fbd41ba](https://github.com/MattJColes/lgtmaybe/commit/fbd41ba3727c6b13ff6aa9c3ad9575fdf0c4ca98))
* rewrite the configuration and feature guides in plain language ([#744](https://github.com/MattJColes/lgtmaybe/issues/744)) ([0b8bf4d](https://github.com/MattJColes/lgtmaybe/commit/0b8bf4df81cb57c03d10fcfba624c9350c4ea468))
* rewrite the homepage, README, tutorial and explanation pages in plain language ([#741](https://github.com/MattJColes/lgtmaybe/issues/741)) ([ac92c47](https://github.com/MattJColes/lgtmaybe/commit/ac92c476b0af05bbf5add407b8e16053aac26d9f))
* rewrite the install, provider and host guides in plain language ([#743](https://github.com/MattJColes/lgtmaybe/issues/743)) ([2542169](https://github.com/MattJColes/lgtmaybe/commit/2542169eb84fd96429c9f9f6863aaa7d7385a2fe))

## [2.12.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.11.1...lgtmaybe-v2.12.0) (2026-10-13)


### Features

* **azure-devops:** resolve finding threads once they are fixed ([#725](https://github.com/MattJColes/lgtmaybe/issues/725)) ([8834d94](https://github.com/MattJColes/lgtmaybe/commit/8834d9478ebaf87956936c26fb2f4e9aea5ae408))
* **azure-devops:** review Azure DevOps Repos pull requests ([#698](https://github.com/MattJColes/lgtmaybe/issues/698)) ([daea409](https://github.com/MattJColes/lgtmaybe/commit/daea409d80513c592fd6fa75d1e639d6cb834fe9))
* calibrate reviews with a project profile ([#687](https://github.com/MattJColes/lgtmaybe/issues/687)) ([04a3a1c](https://github.com/MattJColes/lgtmaybe/commit/04a3a1cdd07cc4a751acc5bd212f1605a15046fd))
* **cli:** add --format sarif for code-scanning upload ([#694](https://github.com/MattJColes/lgtmaybe/issues/694)) ([f742b48](https://github.com/MattJColes/lgtmaybe/commit/f742b48d6b85c1cc546903ed0168249c84b96777))
* **cli:** first-run configuration: detecting config init, progressive help, no llama3 default ([#696](https://github.com/MattJColes/lgtmaybe/issues/696)) ([ac3af9f](https://github.com/MattJColes/lgtmaybe/commit/ac3af9f658a6c97e5312e27c20ae073dfd782f00))
* **cli:** serve local reviews to coding agents over MCP ([#695](https://github.com/MattJColes/lgtmaybe/issues/695)) ([73a4f42](https://github.com/MattJColes/lgtmaybe/commit/73a4f42d677a8d8ba25aa2d9ebf95fb445a834ff))
* **gitlab:** incremental re-review and thumbs-down feedback ([#697](https://github.com/MattJColes/lgtmaybe/issues/697)) ([c70fa37](https://github.com/MattJColes/lgtmaybe/commit/c70fa373320ca5dec8bcccc4c8612434a2053008))
* pre-commit framework hooks and a local --fail-on exit code ([#693](https://github.com/MattJColes/lgtmaybe/issues/693)) ([d6d44da](https://github.com/MattJColes/lgtmaybe/commit/d6d44da8e39e37d8be4d003b449fbe75357c713d))
* **provider:** say when a configured temperature never reached the model ([#692](https://github.com/MattJColes/lgtmaybe/issues/692)) ([5b315a7](https://github.com/MattJColes/lgtmaybe/commit/5b315a742f91f31d764900332d432d2c2247cf37))
* **provider:** step reasoning effort only to levels the model accepts ([#690](https://github.com/MattJColes/lgtmaybe/issues/690)) ([f5f5507](https://github.com/MattJColes/lgtmaybe/commit/f5f55077bc38875982be26f822da0c0bd22970e0))


### Bug Fixes

* **cli:** refuse non-github.com hosts for GitHub PR URLs ([#707](https://github.com/MattJColes/lgtmaybe/issues/707)) ([dea30fe](https://github.com/MattJColes/lgtmaybe/commit/dea30fee3cfea31b5bbc3b9b4dd258d551c0cc30))
* **compress:** split diff and file text on newline only ([#713](https://github.com/MattJColes/lgtmaybe/issues/713)) ([2ac53b8](https://github.com/MattJColes/lgtmaybe/commit/2ac53b84900d50c41a7c52a09dd1e8d6b97ffc62))
* **engine:** a rescued split piece doesn't re-send the oversized whole batch ([#712](https://github.com/MattJColes/lgtmaybe/issues/712)) ([7dd9f69](https://github.com/MattJColes/lgtmaybe/commit/7dd9f698737ac054cb9db16f34e42181307f55c9))
* **engine:** filter before dedupe, keep distinct scan hits, gate unattributed code-health ([#717](https://github.com/MattJColes/lgtmaybe/issues/717)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **forge:** trust only lgtmaybe's own comments for ids and upserts ([#721](https://github.com/MattJColes/lgtmaybe/issues/721)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **gitea:** don't stop paging at a short page ([#714](https://github.com/MattJColes/lgtmaybe/issues/714)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **gitea:** only collaborators with write access can run slash commands ([#706](https://github.com/MattJColes/lgtmaybe/issues/706)) ([50079e3](https://github.com/MattJColes/lgtmaybe/commit/50079e390101a38ad398ad97f966f549999fa7c8))
* **gitea:** refresh the overview on a push, which Gitea reports as synchronized ([#701](https://github.com/MattJColes/lgtmaybe/issues/701)) ([944540f](https://github.com/MattJColes/lgtmaybe/commit/944540f10c7e064b27174f93f7ea798b140200e9))
* **github:** don't overwrite a completed summary when a run fails ([#722](https://github.com/MattJColes/lgtmaybe/issues/722)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **github:** read the last watermark and strip forged ones from model prose ([#699](https://github.com/MattJColes/lgtmaybe/issues/699)) ([0a2dc74](https://github.com/MattJColes/lgtmaybe/commit/0a2dc74aa403ffb04cd77ab63c90db765f849bcc))
* **local:** don't let a user's textconv filter rewrite the local diff ([#729](https://github.com/MattJColes/lgtmaybe/issues/729)) ([a78f514](https://github.com/MattJColes/lgtmaybe/commit/a78f5144e1e828f8a702f37b6805be87f0952b59))
* **local:** pin git diff output format against user config ([#708](https://github.com/MattJColes/lgtmaybe/issues/708)) ([e4806e7](https://github.com/MattJColes/lgtmaybe/commit/e4806e71b27a06cbcdf836becdfcd6801da04a24))
* **logging:** actually redact registered secrets from logs ([#716](https://github.com/MattJColes/lgtmaybe/issues/716)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* never report LGTM when nothing was reviewed ([#720](https://github.com/MattJColes/lgtmaybe/issues/720)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **overview:** render paths as single-line, escaped code spans ([#719](https://github.com/MattJColes/lgtmaybe/issues/719)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **parse:** one invalid finding no longer drops its siblings ([#705](https://github.com/MattJColes/lgtmaybe/issues/705)) ([c08178e](https://github.com/MattJColes/lgtmaybe/commit/c08178e89da5bbf65fa594185018367940d14666))
* **provider:** drop prompt_cache_key when an endpoint rejects it ([#711](https://github.com/MattJColes/lgtmaybe/issues/711)) ([35f7b09](https://github.com/MattJColes/lgtmaybe/commit/35f7b0904de596070fdfabfab35ad15ef12cd437))
* **provider:** fit a small context window instead of keeping the 100k default ([#709](https://github.com/MattJColes/lgtmaybe/issues/709)) ([b28da17](https://github.com/MattJColes/lgtmaybe/commit/b28da175fe8b00f1197f2463be95a34a3f4f97ae))
* **provider:** handle Azure and Vertex ambient auth edge cases ([#710](https://github.com/MattJColes/lgtmaybe/issues/710)) ([6e79063](https://github.com/MattJColes/lgtmaybe/commit/6e79063acb0d85348ab0b45ee2780fe68d880c65))
* **provider:** honour reflect_model and triage_model ([#702](https://github.com/MattJColes/lgtmaybe/issues/702)) ([4ab4d03](https://github.com/MattJColes/lgtmaybe/commit/4ab4d030631745bead98fa13e034a70665374557))
* **redact:** stop at line ends, bound the PEM scan, catch quoted keys ([bee1c81](https://github.com/MattJColes/lgtmaybe/commit/bee1c81fea6850590beccc4fe55e2b29043cba8e))
* **risk:** security path signal matches words, not substrings; label scanner security hits ([#715](https://github.com/MattJColes/lgtmaybe/issues/715)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **static-analysis:** the PR can't reconfigure or blind its own scanners ([#718](https://github.com/MattJColes/lgtmaybe/issues/718)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))
* **suppress:** a PR-authored pragma can't hide high/critical security findings ([03d5869](https://github.com/MattJColes/lgtmaybe/commit/03d5869738085188df6fc271e3b4b354f77baced))
* trust only the finding ids the adapter appends, not ones in a suggestion ([#724](https://github.com/MattJColes/lgtmaybe/issues/724)) ([fee4cb9](https://github.com/MattJColes/lgtmaybe/commit/fee4cb9602771f88042087919b8ac0a937c6fecf))


### Performance Improvements

* **github:** post re-run findings in one review; skip deleted files' head text ([#723](https://github.com/MattJColes/lgtmaybe/issues/723)) ([a412155](https://github.com/MattJColes/lgtmaybe/commit/a412155b58f776c2f5499bef2a63896c4d106ecb))


### Dependencies

* bump the python-dependencies group across 1 directory with 13 updates ([#686](https://github.com/MattJColes/lgtmaybe/issues/686)) ([4a331ce](https://github.com/MattJColes/lgtmaybe/commit/4a331ce7d1a71baf621696086958d31a7cab2aee))


### Documentation

* full clarity and accuracy pass across the docs tree ([#689](https://github.com/MattJColes/lgtmaybe/issues/689)) ([100d087](https://github.com/MattJColes/lgtmaybe/commit/100d0870fc8bab1f8d50fb165094798189d07ced))
* **gitlab,gitea:** warn that MR/PR pipelines run the request's own CI config ([#700](https://github.com/MattJColes/lgtmaybe/issues/700)) ([98a5d76](https://github.com/MattJColes/lgtmaybe/commit/98a5d7657b9c0abfae5bbe014e37a033495de727))
* refresh model ids for litellm 1.104 ([#691](https://github.com/MattJColes/lgtmaybe/issues/691)) ([44d9643](https://github.com/MattJColes/lgtmaybe/commit/44d9643c11fab70e540d1394e5608c8c0b376b79))

## [2.11.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.11.0...lgtmaybe-v2.11.1) (2026-10-12)


### Bug Fixes

* bind review summaries to authenticated native heads ([#684](https://github.com/MattJColes/lgtmaybe/issues/684)) ([0867057](https://github.com/MattJColes/lgtmaybe/commit/0867057981fa3a845242ba14d281c80cad39c294))
* update vulnerable release dependencies ([#685](https://github.com/MattJColes/lgtmaybe/issues/685)) ([879e4cc](https://github.com/MattJColes/lgtmaybe/commit/879e4cc9a5be9a5d4c451a7ea9fa7a1afcec2f2a))


### Dependencies

* bump the python-dependencies group with 7 updates plus urllib3 to 2.8.0 ([#681](https://github.com/MattJColes/lgtmaybe/issues/681)) ([66f1fff](https://github.com/MattJColes/lgtmaybe/commit/66f1fffff03966e85d2917bef60830a603dba913))

## [2.11.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.10.0...lgtmaybe-v2.11.0) (2026-09-30)


### Features

* **risk:** risk-of-change verdict on every review ([#678](https://github.com/MattJColes/lgtmaybe/issues/678)) ([efc4e3f](https://github.com/MattJColes/lgtmaybe/commit/efc4e3fa1f9d4f2df611ff999b509dee46a1864d))

## [2.10.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.9.1...lgtmaybe-v2.10.0) (2026-09-30)


### Features

* **overview:** skip the auto overview when the PR already diagrams the change ([#675](https://github.com/MattJColes/lgtmaybe/issues/675)) ([c32c70c](https://github.com/MattJColes/lgtmaybe/commit/c32c70c0a48396ad453374c289d4b624198accaa))


### Documentation

* **release:** winget token needs the workflow scope ([#676](https://github.com/MattJColes/lgtmaybe/issues/676)) ([a3b71bd](https://github.com/MattJColes/lgtmaybe/commit/a3b71bdf0d433b27738a1d3dad3f592ec73f8378))

## [2.9.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.9.0...lgtmaybe-v2.9.1) (2026-09-30)


### Bug Fixes

* **parse:** ignore engine-owned fields a reviewing model fills in ([#673](https://github.com/MattJColes/lgtmaybe/issues/673)) ([9569687](https://github.com/MattJColes/lgtmaybe/commit/95696870d793da44572d14f9ca708c73a1547505))


### Dependencies

* bump the python-dependencies group with 6 updates ([#672](https://github.com/MattJColes/lgtmaybe/issues/672)) ([bf97f7d](https://github.com/MattJColes/lgtmaybe/commit/bf97f7dca3d840ad87861570634a23e292e85d90))

## [2.9.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.5...lgtmaybe-v2.9.0) (2026-09-26)


### Features

* **release:** publish linux/arm64 image alongside amd64 ([#671](https://github.com/MattJColes/lgtmaybe/issues/671)) ([072b421](https://github.com/MattJColes/lgtmaybe/commit/072b421fdde915d5834777edc4c1b4a008edc8ac))


### Documentation

* refresh model recommendations from 2.8.5 benchmarks ([#668](https://github.com/MattJColes/lgtmaybe/issues/668)) ([f23bea4](https://github.com/MattJColes/lgtmaybe/commit/f23bea447547eb10203a33c2e4a7675e0215d6e5))
* simplify guidance and clarify privacy scope ([#670](https://github.com/MattJColes/lgtmaybe/issues/670)) ([1a8dc33](https://github.com/MattJColes/lgtmaybe/commit/1a8dc3375c4871428ef8a5a37314347bfcc083b3))

## [2.8.5](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.4...lgtmaybe-v2.8.5) (2026-09-20)


### Bug Fixes

* **github:** skip, not fail, when GitHub refuses to serve a PR's diff ([#665](https://github.com/MattJColes/lgtmaybe/issues/665)) ([381ef96](https://github.com/MattJColes/lgtmaybe/commit/381ef9661f4c5bcca952fbfc0189d453556344a7))
* retain fetched grounding in large-diff reflection rechecks ([#667](https://github.com/MattJColes/lgtmaybe/issues/667)) ([a6ac60f](https://github.com/MattJColes/lgtmaybe/commit/a6ac60f95fd180093756e5d5bbadf27c29ca27b5))

## [2.8.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.3...lgtmaybe-v2.8.4) (2026-09-20)


### Bug Fixes

* **engine:** retry a reasoning-bound step-down once with reasoning off ([#661](https://github.com/MattJColes/lgtmaybe/issues/661)) ([c53d5ac](https://github.com/MattJColes/lgtmaybe/commit/c53d5ac6eadbd4223426555bd02024d4ef1790be))


### Dependencies

* bump the python-dependencies group with 8 updates plus anyio to 4.14.2 ([#664](https://github.com/MattJColes/lgtmaybe/issues/664)) ([5703a0e](https://github.com/MattJColes/lgtmaybe/commit/5703a0e5129bb002382d3c49ebe486ffd6f9a927))

## [2.8.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.2...lgtmaybe-v2.8.3) (2026-09-19)


### Bug Fixes

* **engine:** an active change is not evidence on its own, and unfit means could not fit ([#657](https://github.com/MattJColes/lgtmaybe/issues/657)) ([7e08c85](https://github.com/MattJColes/lgtmaybe/commit/7e08c85b15bd04e4ab0e8ce05a3f7312a02117f1))

## [2.8.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.1...lgtmaybe-v2.8.2) (2026-09-19)


### Bug Fixes

* **engine:** a model's note to itself never posts, and the summary names the lenses that ran ([#655](https://github.com/MattJColes/lgtmaybe/issues/655)) ([d770c07](https://github.com/MattJColes/lgtmaybe/commit/d770c07ca87fd119f0f0d74ac3f0e72e9080c40b))

## [2.8.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.8.0...lgtmaybe-v2.8.1) (2026-09-17)


### Bug Fixes

* **engine:** remedy a parser-detected truncation like any other ([#652](https://github.com/MattJColes/lgtmaybe/issues/652)) ([48b7694](https://github.com/MattJColes/lgtmaybe/commit/48b769472509f5b9b3c425ee3110acd6655cac91))
* **provider:** walk the structured-output ladder on every trigger ([#654](https://github.com/MattJColes/lgtmaybe/issues/654)) ([eb86515](https://github.com/MattJColes/lgtmaybe/commit/eb865153000d663c22938756c9caa8eeaea5a163))


### Dependencies

* bump the python-dependencies group with 8 updates ([#650](https://github.com/MattJColes/lgtmaybe/issues/650)) ([9ab9242](https://github.com/MattJColes/lgtmaybe/commit/9ab92422d6a4366386b886bc03fae7f229a8ecdc))
* raise litellm floor to 1.101.0 for corrected price map ([#653](https://github.com/MattJColes/lgtmaybe/issues/653)) ([916d4cf](https://github.com/MattJColes/lgtmaybe/commit/916d4cff73e1c248177980d67f354407814cf95f))

## [2.8.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.7.0...lgtmaybe-v2.8.0) (2026-09-08)


### Features

* estimate and report review cost in the profile ([#645](https://github.com/MattJColes/lgtmaybe/issues/645)) ([9fb52b8](https://github.com/MattJColes/lgtmaybe/commit/9fb52b8dbdd527994dd1f0a0cc0c4dbd58040cff))
* **provider:** use litellm's capability map for schema, window, and thinking ([#647](https://github.com/MattJColes/lgtmaybe/issues/647)) ([22f4820](https://github.com/MattJColes/lgtmaybe/commit/22f4820678b2ae39b42f8d45db06f7baabe4b966))


### Dependencies

* bump the python-dependencies group with 9 updates ([#649](https://github.com/MattJColes/lgtmaybe/issues/649)) ([9ff8bb8](https://github.com/MattJColes/lgtmaybe/commit/9ff8bb888510f33de026e7ac58a363b9efc61f6a))


### Documentation

* add GLM-5.3 Flash benchmark results and the silent structured-output failure mode ([#648](https://github.com/MattJColes/lgtmaybe/issues/648)) ([e761d6d](https://github.com/MattJColes/lgtmaybe/commit/e761d6d67fcd62c0e964bc87ed886f89cd861c90))

## [2.7.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.6.2...lgtmaybe-v2.7.0) (2026-09-02)


### Features

* report High Impact Areas in a unified change overview comment ([#644](https://github.com/MattJColes/lgtmaybe/issues/644)) ([b1a13cb](https://github.com/MattJColes/lgtmaybe/commit/b1a13cbd74a53ae11b75a5449ae62e240f4b801b))


### Bug Fixes

* **action:** keep config file optional ([#637](https://github.com/MattJColes/lgtmaybe/issues/637)) ([07a1eeb](https://github.com/MattJColes/lgtmaybe/commit/07a1eeb54d55f7c9897b59c40d9c4275cc1ff9fb))
* **action:** reject unsupported GHES hosts ([#625](https://github.com/MattJColes/lgtmaybe/issues/625)) ([60a7857](https://github.com/MattJColes/lgtmaybe/commit/60a78575d082a127d491370e4facc91b5dfa0e6b))
* **aws:** defer credentials to sdk ([#622](https://github.com/MattJColes/lgtmaybe/issues/622)) ([7ba588c](https://github.com/MattJColes/lgtmaybe/commit/7ba588c1ebe12d6dd0dc20833aaaabeb78da5a16))
* bound truncated finding salvage ([#629](https://github.com/MattJColes/lgtmaybe/issues/629)) ([a89bd5b](https://github.com/MattJColes/lgtmaybe/commit/a89bd5ba41fd740786eafb2f7236a123cfeb114f))
* bound unpaginated Gitea reads ([#638](https://github.com/MattJColes/lgtmaybe/issues/638)) ([df479f8](https://github.com/MattJColes/lgtmaybe/commit/df479f8b9f977ff851d0bd8df54f16537e626351))
* budget context for reviewed files ([#603](https://github.com/MattJColes/lgtmaybe/issues/603)) ([8e53d1c](https://github.com/MattJColes/lgtmaybe/commit/8e53d1c6230c0a05c0fdff265cea4cab4d2bb527))
* cache Docker dependency layer ([#595](https://github.com/MattJColes/lgtmaybe/issues/595)) ([ed3e0d1](https://github.com/MattJColes/lgtmaybe/commit/ed3e0d1e5aa04c8aadb1c6b0f578b2dbfcb6f6aa))
* cap files after triage ranking ([#609](https://github.com/MattJColes/lgtmaybe/issues/609)) ([7e043af](https://github.com/MattJColes/lgtmaybe/commit/7e043af7687910bf9c24423d6fbb1b849c3fde3c))
* **cli:** disclose incomplete JSON reviews ([#610](https://github.com/MattJColes/lgtmaybe/issues/610)) ([7dee13b](https://github.com/MattJColes/lgtmaybe/commit/7dee13bd0312562f03002291ef7d37285bebd7af))
* **compress:** expand zero-length hunks correctly ([#612](https://github.com/MattJColes/lgtmaybe/issues/612)) ([437f956](https://github.com/MattJColes/lgtmaybe/commit/437f956438be1560a090b9064528b88f2b8cb51c))
* distinguish finding identity sides ([#617](https://github.com/MattJColes/lgtmaybe/issues/617)) ([d9a05dd](https://github.com/MattJColes/lgtmaybe/commit/d9a05dd955a34e96e1bf31847dc8cbd94bff89fa))
* enable manifest scan before prefetch ([#626](https://github.com/MattJColes/lgtmaybe/issues/626)) ([3496e13](https://github.com/MattJColes/lgtmaybe/commit/3496e130387d3c9ea863ae70d108f4c18feffe3e))
* **engine:** preserve scanner findings on model failure ([#615](https://github.com/MattJColes/lgtmaybe/issues/615)) ([97904bb](https://github.com/MattJColes/lgtmaybe/commit/97904bbc0b1972459c67571e4ef1b376a5f8cdc2))
* **gitlab:** preserve renamed file paths ([#619](https://github.com/MattJColes/lgtmaybe/issues/619)) ([beda46e](https://github.com/MattJColes/lgtmaybe/commit/beda46ed5a524d640a966a53cbddecfb65175435))
* ignore root files in split heuristic ([#611](https://github.com/MattJColes/lgtmaybe/issues/611)) ([0981b51](https://github.com/MattJColes/lgtmaybe/commit/0981b51d56b8180e3306ada2f189362d1ad1c585))
* neutralise findings before reflection ([#633](https://github.com/MattJColes/lgtmaybe/issues/633)) ([77100b2](https://github.com/MattJColes/lgtmaybe/commit/77100b2fe446d5b1653351abd5109560f2f5c86d))
* **ollama:** preserve chat message roles ([#631](https://github.com/MattJColes/lgtmaybe/issues/631)) ([46f70fd](https://github.com/MattJColes/lgtmaybe/commit/46f70fd01e6127ba1ba27df3b97b711000708d43))
* pair GitLab context line positions ([#632](https://github.com/MattJColes/lgtmaybe/issues/632)) ([e42f842](https://github.com/MattJColes/lgtmaybe/commit/e42f8421379aef7529068781727331344469f957))
* preserve Azure authentication errors ([#623](https://github.com/MattJColes/lgtmaybe/issues/623)) ([e7459a1](https://github.com/MattJColes/lgtmaybe/commit/e7459a1ad998bbf8c6419c0fb1199af0517f93c2))
* preserve duplicate forge findings ([#621](https://github.com/MattJColes/lgtmaybe/issues/621)) ([61de578](https://github.com/MattJColes/lgtmaybe/commit/61de57863ba3567d1ed8a9623e562c6d05d86cb0))
* preserve header-like diff content ([#639](https://github.com/MattJColes/lgtmaybe/issues/639)) ([c6cfd5e](https://github.com/MattJColes/lgtmaybe/commit/c6cfd5eb291ad8b6553ef7d0eb17263ce4a379bf))
* preserve JSON string content during repair ([#642](https://github.com/MattJColes/lgtmaybe/issues/642)) ([2fa7e52](https://github.com/MattJColes/lgtmaybe/commit/2fa7e52fe629d7cf09a19975c023ddef34eaa574))
* prevent quadratic token redaction ([#636](https://github.com/MattJColes/lgtmaybe/issues/636)) ([cc6100f](https://github.com/MattJColes/lgtmaybe/commit/cc6100f5e3e59fe7db3a916ff32b5130465fd8f0))
* protect scanner findings from feedback ([#635](https://github.com/MattJColes/lgtmaybe/issues/635)) ([27725d6](https://github.com/MattJColes/lgtmaybe/commit/27725d652fd7c8e6706b4b5990e5f5574cada8b6))
* redact exact captured secret span ([#643](https://github.com/MattJColes/lgtmaybe/issues/643)) ([06afc05](https://github.com/MattJColes/lgtmaybe/commit/06afc05167af32f1cde0679704f5cadb6c649e94))
* reject truncated GitHub comparisons ([#616](https://github.com/MattJColes/lgtmaybe/issues/616)) ([6a511c8](https://github.com/MattJColes/lgtmaybe/commit/6a511c8810b5dac1f12b976c122cc98fb18190df))
* reject unknown config get keys ([#608](https://github.com/MattJColes/lgtmaybe/issues/608)) ([7e5516f](https://github.com/MattJColes/lgtmaybe/commit/7e5516fbbeff2a3f3fd22886c73d40899a2d217b))
* remember rejected model parameters ([#602](https://github.com/MattJColes/lgtmaybe/issues/602)) ([3d0ae9f](https://github.com/MattJColes/lgtmaybe/commit/3d0ae9f4ea15e0cb9620ae18cd3692f75e01a087))
* remove needless review code ([#597](https://github.com/MattJColes/lgtmaybe/issues/597)) ([c1396b0](https://github.com/MattJColes/lgtmaybe/commit/c1396b070a5279d7d6321888e822edb16587f7c5))
* report unsplit parser truncation ([#614](https://github.com/MattJColes/lgtmaybe/issues/614)) ([96d7a8b](https://github.com/MattJColes/lgtmaybe/commit/96d7a8b782207d0a39f752fae4af2048f04772fc))
* retain schema retry salvage ([#613](https://github.com/MattJColes/lgtmaybe/issues/613)) ([7fd5b26](https://github.com/MattJColes/lgtmaybe/commit/7fd5b26b419bd4fc652e43513e6eb56540196639))
* retry GitHub writes after rate limits ([#618](https://github.com/MattJColes/lgtmaybe/issues/618)) ([9d64134](https://github.com/MattJColes/lgtmaybe/commit/9d641349a428831e505dadf1a88cc80ebdd32c26))
* root local symbols at repository ([#606](https://github.com/MattJColes/lgtmaybe/issues/606)) ([583e5eb](https://github.com/MattJColes/lgtmaybe/commit/583e5eb5dc7fe692587f3cc8f61629293bc6cd1a))
* salvage rejected initial review comments ([#630](https://github.com/MattJColes/lgtmaybe/issues/630)) ([7e813b5](https://github.com/MattJColes/lgtmaybe/commit/7e813b5a1d289cb34d6700e8984683d071ffaf10))
* **security:** isolate static analysis config ([#640](https://github.com/MattJColes/lgtmaybe/issues/640)) ([66aa950](https://github.com/MattJColes/lgtmaybe/commit/66aa950c7fb9e9e450b93c9fb059dd0f178899a5))
* **security:** keep clone token out of argv ([#628](https://github.com/MattJColes/lgtmaybe/issues/628)) ([d94a7f6](https://github.com/MattJColes/lgtmaybe/commit/d94a7f60f812b4d22fdb0db5594f7d3d915f2226))
* **security:** redact AWS secret credentials ([#634](https://github.com/MattJColes/lgtmaybe/issues/634)) ([38a354d](https://github.com/MattJColes/lgtmaybe/commit/38a354d1d49e2ceb39e775d9daaf8aa5b453a300))
* split diffs only on newline bytes ([#641](https://github.com/MattJColes/lgtmaybe/issues/641)) ([6cfe9dd](https://github.com/MattJColes/lgtmaybe/commit/6cfe9dd02f51ad65e7d20f79d35ab4bc82f2ff48))
* surface config file errors cleanly ([#627](https://github.com/MattJColes/lgtmaybe/issues/627)) ([7db160f](https://github.com/MattJColes/lgtmaybe/commit/7db160f1c1a1c0f0aa021c5597cd7489e8eab4f5))


### Performance Improvements

* **github:** cache review thread walk ([#607](https://github.com/MattJColes/lgtmaybe/issues/607)) ([796dbbd](https://github.com/MattJColes/lgtmaybe/commit/796dbbd258cc1db02d78916539efe27f5d4ee383))
* **github:** request larger review pages ([#604](https://github.com/MattJColes/lgtmaybe/issues/604)) ([c9c13b8](https://github.com/MattJColes/lgtmaybe/commit/c9c13b8d32c8b32a13a81397a1317f624636977d))
* **gitlab:** cache merge request notes ([#600](https://github.com/MattJColes/lgtmaybe/issues/600)) ([6512ae7](https://github.com/MattJColes/lgtmaybe/commit/6512ae793a7cc2c801babb8b726ee13024ec3f7f))
* **local:** remove redundant git subprocesses ([#596](https://github.com/MattJColes/lgtmaybe/issues/596)) ([21f9369](https://github.com/MattJColes/lgtmaybe/commit/21f9369db409350cf433854224aec595307e86cc))
* scan JSON delimiters once ([#599](https://github.com/MattJColes/lgtmaybe/issues/599)) ([3b1f256](https://github.com/MattJColes/lgtmaybe/commit/3b1f256a7f0aa7a3506f16a838998e6ff431ccc6))
* skip supplied cache key derivation ([#601](https://github.com/MattJColes/lgtmaybe/issues/601)) ([deea912](https://github.com/MattJColes/lgtmaybe/commit/deea912051f6a0fcef33e8c32ff16dff1dca263d))


### Dependencies

* bump the python-dependencies group with 7 updates ([#546](https://github.com/MattJColes/lgtmaybe/issues/546)) ([712ec3e](https://github.com/MattJColes/lgtmaybe/commit/712ec3e97d456d441d24c8f9b13d0df5ee8083e9))


### Documentation

* clarify Azure credential precedence ([#624](https://github.com/MattJColes/lgtmaybe/issues/624)) ([3748f3f](https://github.com/MattJColes/lgtmaybe/commit/3748f3fd673b5aa4eb1b4de3094f8ae54c8180a8))
* correct automatic concurrency defaults ([#605](https://github.com/MattJColes/lgtmaybe/issues/605)) ([77489c7](https://github.com/MattJColes/lgtmaybe/commit/77489c78e6a8116a0216e0949fd584142c1e3863))

## [2.6.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.6.1...lgtmaybe-v2.6.2) (2026-08-26)


### Bug Fixes

* **diff:** preserve paths containing header delimiters ([#545](https://github.com/MattJColes/lgtmaybe/issues/545)) ([9adfc7e](https://github.com/MattJColes/lgtmaybe/commit/9adfc7eb6ce372e995471381803a9debdfe2a5f3))
* **forge:** preserve self-hosted URL schemes ([#544](https://github.com/MattJColes/lgtmaybe/issues/544)) ([02a18fd](https://github.com/MattJColes/lgtmaybe/commit/02a18fd90a3b9e4851a44e6b51037e876540639d))
* **gitlab:** allow resolved findings to return ([#542](https://github.com/MattJColes/lgtmaybe/issues/542)) ([2caf5e7](https://github.com/MattJColes/lgtmaybe/commit/2caf5e7d2bb233f8a91bdeeb3e6c58577dadb42d))
* **gitlab:** preserve CI server port ([#543](https://github.com/MattJColes/lgtmaybe/issues/543)) ([ea42610](https://github.com/MattJColes/lgtmaybe/commit/ea42610715654c99857a49930228333d1e0aa1a0))
* **gitlab:** preserve rejected inline findings ([#541](https://github.com/MattJColes/lgtmaybe/issues/541)) ([f9d439c](https://github.com/MattJColes/lgtmaybe/commit/f9d439cd29cb1c9fc28205af79e946a8d6b6bd87))


### Documentation

* explain fallback model behavior ([#539](https://github.com/MattJColes/lgtmaybe/issues/539)) ([438b7ae](https://github.com/MattJColes/lgtmaybe/commit/438b7aebeef60067fca506915b3ff9a594edced2))

## [2.6.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.6.0...lgtmaybe-v2.6.1) (2026-08-26)


### Bug Fixes

* fall back to full review after merge ([#538](https://github.com/MattJColes/lgtmaybe/issues/538)) ([f4858ac](https://github.com/MattJColes/lgtmaybe/commit/f4858ac36be2be4d1ba7dfe6efd0ea5573a53241))
* **provider:** read bedrock's Converse-level structured-output refusals ([#536](https://github.com/MattJColes/lgtmaybe/issues/536)) ([071282b](https://github.com/MattJColes/lgtmaybe/commit/071282b5df2b5685429bde52b92d2a4079c5be6b))

## [2.6.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.5.1...lgtmaybe-v2.6.0) (2026-08-25)


### Features

* escalate a truncated lens to the fallback model last, not first ([#534](https://github.com/MattJColes/lgtmaybe/issues/534)) ([8bdfebb](https://github.com/MattJColes/lgtmaybe/commit/8bdfebb05387626f806069991e2d790299982f8b))

## [2.5.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.5.0...lgtmaybe-v2.5.1) (2026-08-24)


### Bug Fixes

* **provider:** send bedrock a schema subset its validator accepts ([#533](https://github.com/MattJColes/lgtmaybe/issues/533)) ([91a8cfc](https://github.com/MattJColes/lgtmaybe/commit/91a8cfcd8c92741b8ba04a3b26680260c90053ca)), closes [#531](https://github.com/MattJColes/lgtmaybe/issues/531)


### Dependencies

* bump the python-dependencies group with 9 updates ([#530](https://github.com/MattJColes/lgtmaybe/issues/530)) ([dfe686c](https://github.com/MattJColes/lgtmaybe/commit/dfe686c2f605c0f8e4131091a3213bf357631a98))

## [2.5.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.4.0...lgtmaybe-v2.5.0) (2026-08-20)


### Features

* hold the advisory lenses to the severity their prompt asks for ([#529](https://github.com/MattJColes/lgtmaybe/issues/529)) ([c9aab3c](https://github.com/MattJColes/lgtmaybe/commit/c9aab3cee44d673d73d4e48ece81f07d073a2d2b))


### Bug Fixes

* count tokens in the model's own tokenizer and reserve prompt overhead ([#528](https://github.com/MattJColes/lgtmaybe/issues/528)) ([d41dab9](https://github.com/MattJColes/lgtmaybe/commit/d41dab9418985564ebed397e132a93ccf3932c5f)), closes [#509](https://github.com/MattJColes/lgtmaybe/issues/509)
* escape the file path when fetching file contents ([#522](https://github.com/MattJColes/lgtmaybe/issues/522)) ([c244bf7](https://github.com/MattJColes/lgtmaybe/commit/c244bf75b3b645fdb4a0d9f7e82b21265608fc89)), closes [#508](https://github.com/MattJColes/lgtmaybe/issues/508)
* honour resolve_fixed on GitLab ([#525](https://github.com/MattJColes/lgtmaybe/issues/525)) ([6f5efe5](https://github.com/MattJColes/lgtmaybe/commit/6f5efe5193907425c5ee1ed9037b12e77bda94e4)), closes [#502](https://github.com/MattJColes/lgtmaybe/issues/502)
* read a fenced reply in /ask and follow-up validation ([#523](https://github.com/MattJColes/lgtmaybe/issues/523)) ([ae4e650](https://github.com/MattJColes/lgtmaybe/commit/ae4e650f6a2034214a8e321b7be089cff777cba3)), closes [#510](https://github.com/MattJColes/lgtmaybe/issues/510) [#511](https://github.com/MattJColes/lgtmaybe/issues/511)
* read a self-hosted server's tool-call rejection wording ([#526](https://github.com/MattJColes/lgtmaybe/issues/526)) ([3e3a200](https://github.com/MattJColes/lgtmaybe/commit/3e3a20007a5d94b0d6cdb610596ff6e73f1ef820)), closes [#499](https://github.com/MattJColes/lgtmaybe/issues/499)


### Performance Improvements

* overlap the per-file boundary scans and guard the flood counter ([#524](https://github.com/MattJColes/lgtmaybe/issues/524)) ([70b87e5](https://github.com/MattJColes/lgtmaybe/commit/70b87e554002ebe25be0ab4e5b824e56c6b28782)), closes [#505](https://github.com/MattJColes/lgtmaybe/issues/505) [#506](https://github.com/MattJColes/lgtmaybe/issues/506)


### Documentation

* correct the gitea token scopes and drop a flag that does not exist ([#527](https://github.com/MattJColes/lgtmaybe/issues/527)) ([fd36563](https://github.com/MattJColes/lgtmaybe/commit/fd36563a21daa68c8899863f54ec411f8a963508)), closes [#500](https://github.com/MattJColes/lgtmaybe/issues/500) [#501](https://github.com/MattJColes/lgtmaybe/issues/501)
* rescore the model-choice tables and correct three recommendations ([#512](https://github.com/MattJColes/lgtmaybe/issues/512)) ([d9953cc](https://github.com/MattJColes/lgtmaybe/commit/d9953ccdbd568e022d345aabf7656f83e93d74a0))

## [2.4.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.3.0...lgtmaybe-v2.4.0) (2026-08-19)


### Features

* review merge requests on GitLab ([#482](https://github.com/MattJColes/lgtmaybe/issues/482)) ([adb87b9](https://github.com/MattJColes/lgtmaybe/commit/adb87b9c3bd6936467d3a21841a74842b167d61a))
* review pull requests on Gitea ([#481](https://github.com/MattJColes/lgtmaybe/issues/481)) ([b46d34a](https://github.com/MattJColes/lgtmaybe/commit/b46d34a7d2762beac567a00cf114796ca5df040d))


### Bug Fixes

* bound runaway model output that floods a review ([#484](https://github.com/MattJColes/lgtmaybe/issues/484)) ([90f1511](https://github.com/MattJColes/lgtmaybe/commit/90f1511773e1c366190b284bfcafcb48f53cbf0b))


### Documentation

* add benchmark model selection guide ([#472](https://github.com/MattJColes/lgtmaybe/issues/472)) ([9a47534](https://github.com/MattJColes/lgtmaybe/commit/9a475349edcfcfaf20bdb3bac114355f83463c3f))
* cover GitLab and Gitea across the documentation ([#483](https://github.com/MattJColes/lgtmaybe/issues/483)) ([baf0660](https://github.com/MattJColes/lgtmaybe/commit/baf0660a07d1964d6a28d35fb9b0a97299d05ff0))
* cut table-restating detail from the review-model notes ([#478](https://github.com/MattJColes/lgtmaybe/issues/478)) ([adfb0a9](https://github.com/MattJColes/lgtmaybe/commit/adfb0a923c7cf16592a34bb287cf9dbc34a674eb))
* define the benchmark suites before the tables that use them ([#479](https://github.com/MattJColes/lgtmaybe/issues/479)) ([4d30161](https://github.com/MattJColes/lgtmaybe/commit/4d3016111faef896a50bbe3d8b54c0331ef71a46))
* make the review-model guide read more naturally ([#475](https://github.com/MattJColes/lgtmaybe/issues/475)) ([0bf32a7](https://github.com/MattJColes/lgtmaybe/commit/0bf32a772214461998258e4e54981ea079dcc668))
* plainer opening for the choose-a-review-model page ([#476](https://github.com/MattJColes/lgtmaybe/issues/476)) ([364f1a6](https://github.com/MattJColes/lgtmaybe/commit/364f1a6628e82da44f861637176df0f48ea9ab30))
* remove marketing phrasing from the review-model guide ([#477](https://github.com/MattJColes/lgtmaybe/issues/477)) ([2b45195](https://github.com/MattJColes/lgtmaybe/commit/2b45195f6352242af57281233e9d1678ce5bd3d1))

## [2.3.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.2.0...lgtmaybe-v2.3.0) (2026-08-18)


### Features

* **provider:** keep structured output on routes that reject response_format ([#470](https://github.com/MattJColes/lgtmaybe/issues/470)) ([28830c2](https://github.com/MattJColes/lgtmaybe/commit/28830c23e19dfbd895a1d357a094fb8a78e0eba5))

## [2.2.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.1.4...lgtmaybe-v2.2.0) (2026-08-17)


### Features

* **cli:** give the profile a machine-readable form, and stop it corrupting stdout ([#460](https://github.com/MattJColes/lgtmaybe/issues/460)) ([ff86872](https://github.com/MattJColes/lgtmaybe/commit/ff86872d1fcda2b93b27f374b90561336c1ed98d))
* **engine:** re-ask a lens without the schema when its reply won't parse ([#463](https://github.com/MattJColes/lgtmaybe/issues/463)) ([2a241cd](https://github.com/MattJColes/lgtmaybe/commit/2a241cd723512a80a27030fbce252c6851afc506)), closes [#454](https://github.com/MattJColes/lgtmaybe/issues/454)
* **evals:** run each fixture N times so flaky and reproducible failures separate ([#461](https://github.com/MattJColes/lgtmaybe/issues/461)) ([b8d0568](https://github.com/MattJColes/lgtmaybe/commit/b8d0568187c608fc474b07d9ebe0267d3b48589e)), closes [#458](https://github.com/MattJColes/lgtmaybe/issues/458)
* make structured-output compliance failures diagnosable and survivable ([#450](https://github.com/MattJColes/lgtmaybe/issues/450)) ([d1c4f4d](https://github.com/MattJColes/lgtmaybe/commit/d1c4f4d0dc7389ff72412dca30d179d53693b96b))


### Bug Fixes

* **engine:** don't re-ask a lens whose schema the adapter already stripped ([#465](https://github.com/MattJColes/lgtmaybe/issues/465)) ([60d7944](https://github.com/MattJColes/lgtmaybe/commit/60d79447b0f647f5406c493204bafbc4ee2796ab))
* **provider:** don't step down an effort the route would discard ([#459](https://github.com/MattJColes/lgtmaybe/issues/459)) ([464b5b6](https://github.com/MattJColes/lgtmaybe/commit/464b5b65099af7fda943ee905513787379adea60))
* **provider:** give a reasoning-bound truncation a lever when no effort was set ([#452](https://github.com/MattJColes/lgtmaybe/issues/452)) ([abe7dac](https://github.com/MattJColes/lgtmaybe/commit/abe7dac224caa5f87e70d546726acb030bd52308))


### Dependencies

* bump the python-dependencies group with 8 updates ([#449](https://github.com/MattJColes/lgtmaybe/issues/449)) ([047e8b4](https://github.com/MattJColes/lgtmaybe/commit/047e8b4302e17f57ed9d2137963d9c2a4f69f471))

## [2.1.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.1.3...lgtmaybe-v2.1.4) (2026-08-14)


### Bug Fixes

* **release:** make the homebrew gate wait for the PyPI publish ([#447](https://github.com/MattJColes/lgtmaybe/issues/447)) ([1806faf](https://github.com/MattJColes/lgtmaybe/commit/1806fafaf1415c158c067cc6fed54d11fa3f0828))

## [2.1.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.1.2...lgtmaybe-v2.1.3) (2026-08-14)


### Bug Fixes

* **github:** post re-run inline findings when the run was incomplete ([#445](https://github.com/MattJColes/lgtmaybe/issues/445)) ([d145b70](https://github.com/MattJColes/lgtmaybe/commit/d145b70aa6bf0ca8a8d6889efaf57dd8b59b0374))

## [2.1.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.1.1...lgtmaybe-v2.1.2) (2026-08-14)


### Bug Fixes

* trace review findings through profile ([#441](https://github.com/MattJColes/lgtmaybe/issues/441)) ([8f21f4d](https://github.com/MattJColes/lgtmaybe/commit/8f21f4db2c8f4df6a56d2acae6e0a603f63aef77))

## [2.1.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.1.0...lgtmaybe-v2.1.1) (2026-08-14)


### Bug Fixes

* **github:** preserve findings rejected by GitHub ([#438](https://github.com/MattJColes/lgtmaybe/issues/438)) ([801d195](https://github.com/MattJColes/lgtmaybe/commit/801d195cbc1a78af3ac396a24d86571f8791b0e4))

## [2.1.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.0.1...lgtmaybe-v2.1.0) (2026-08-13)


### Features

* **engine:** retry a reasoning-bound truncation at a lower effort ([#434](https://github.com/MattJColes/lgtmaybe/issues/434)) ([83e3736](https://github.com/MattJColes/lgtmaybe/commit/83e37366d3909c2a63e56b19ef410765f6b10c3e))
* **engine:** tell every lens what it was not shown ([#433](https://github.com/MattJColes/lgtmaybe/issues/433)) ([495bf40](https://github.com/MattJColes/lgtmaybe/commit/495bf40eb9884e29a6197180aa74b2aabf4e0e9d))
* **profiling:** report the reasoning share of every call, not just failed ones ([#436](https://github.com/MattJColes/lgtmaybe/issues/436)) ([35fa139](https://github.com/MattJColes/lgtmaybe/commit/35fa139e97bc66b5b3aed50e3ad83fb6f98b7cca))

## [2.0.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v2.0.0...lgtmaybe-v2.0.1) (2026-08-13)


### Bug Fixes

* align GitHub Action with v2 ([#430](https://github.com/MattJColes/lgtmaybe/issues/430)) ([386b9d4](https://github.com/MattJColes/lgtmaybe/commit/386b9d4c250c5adeccf05b9876aed3ebb0f7f0f5))
* **prompt:** close the seam between humility and the gap carve-out ([#428](https://github.com/MattJColes/lgtmaybe/issues/428)) ([0d09eb4](https://github.com/MattJColes/lgtmaybe/commit/0d09eb4a06c45cf78c7414501e9a3b5a3380b707))

## [2.0.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.14.1...lgtmaybe-v2.0.0) (2026-08-13)


### ⚠ BREAKING CHANGES

* remove answer_replies from configuration and Action inputs.
* remove legacy prompt cache path ([#399](https://github.com/MattJColes/lgtmaybe/issues/399))

### Features

* clarify user-facing review responses ([#405](https://github.com/MattJColes/lgtmaybe/issues/405)) ([59a8b64](https://github.com/MattJColes/lgtmaybe/commit/59a8b64e62e41c43bdb57070b15957e0f997e2d4))
* **cli:** report the running version with --version ([#411](https://github.com/MattJColes/lgtmaybe/issues/411)) ([ac15398](https://github.com/MattJColes/lgtmaybe/commit/ac153987ccb3a315d1706a029f3e511feec40e7a))
* default to medium reasoning, and stop capping local models ([#402](https://github.com/MattJColes/lgtmaybe/issues/402)) ([3028133](https://github.com/MattJColes/lgtmaybe/commit/3028133f245340b2d73916439e5873382f42f4ac))
* **ollama:** cap local output so a review can't decode forever ([#413](https://github.com/MattJColes/lgtmaybe/issues/413)) ([c0c7428](https://github.com/MattJColes/lgtmaybe/commit/c0c7428ebf246f2f23a2251363d4afb1163ea8d2))
* validate findings on follow-up reviews ([#412](https://github.com/MattJColes/lgtmaybe/issues/412)) ([419460a](https://github.com/MattJColes/lgtmaybe/commit/419460a12fed5794f819934414ec37a660ca5889))


### Bug Fixes

* **cli:** scale the local per-call timeout by the fan-out width ([#404](https://github.com/MattJColes/lgtmaybe/issues/404)) ([3385dcd](https://github.com/MattJColes/lgtmaybe/commit/3385dcdd6acff3a1764c19f4ac922bedba5e45bf))
* deterministic ceiling tests, and delete the dead single-stream branch ([#407](https://github.com/MattJColes/lgtmaybe/issues/407)) ([334396e](https://github.com/MattJColes/lgtmaybe/commit/334396ece4af8380e075d5a1009eaf52cf59568a))
* **engine:** rescue a split piece that failed on the provider ([#400](https://github.com/MattJColes/lgtmaybe/issues/400)) ([160fcb0](https://github.com/MattJColes/lgtmaybe/commit/160fcb0a2b7f8e0cb490bfde15317a40880f5b82))
* give a reasoning-bound truncation both levers, and the dogfood cap the headroom ([#418](https://github.com/MattJColes/lgtmaybe/issues/418)) ([ef74cfe](https://github.com/MattJColes/lgtmaybe/commit/ef74cfe4747e56125de17ce6ae1fb690b1e06bee))
* make follow-up thread resolution fail safe ([#419](https://github.com/MattJColes/lgtmaybe/issues/419)) ([ccd0e62](https://github.com/MattJColes/lgtmaybe/commit/ccd0e62cca72d854c094e3cf869ed644f6d63c3d))
* **providers:** read a spent ceiling as a truncation ([#417](https://github.com/MattJColes/lgtmaybe/issues/417)) ([64513ce](https://github.com/MattJColes/lgtmaybe/commit/64513cea4de117f963ec8830b5183d5cf27cc051))
* remove automatic review thread replies ([#408](https://github.com/MattJColes/lgtmaybe/issues/408)) ([d435124](https://github.com/MattJColes/lgtmaybe/commit/d4351244dc1768301da99e232f31c70889b61fa5))
* restore automatic PR diagrams ([#406](https://github.com/MattJColes/lgtmaybe/issues/406)) ([183b8ec](https://github.com/MattJColes/lgtmaybe/commit/183b8ec6080b3f09ea2835ce19f480340e596806))
* **slash:** stop /ask asking the model for a findings object ([#415](https://github.com/MattJColes/lgtmaybe/issues/415)) ([800df1a](https://github.com/MattJColes/lgtmaybe/commit/800df1a533b47ba012ab9b8b37a8566f5074642b))


### Code Refactoring

* remove legacy prompt cache path ([#399](https://github.com/MattJColes/lgtmaybe/issues/399)) ([86f276e](https://github.com/MattJColes/lgtmaybe/commit/86f276ed2e16171f9b2007e875cf0a034c17635a))

## [1.14.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.14.0...lgtmaybe-v1.14.1) (2026-08-13)


### Dependencies

* bump the python-dependencies group with 8 updates ([#375](https://github.com/MattJColes/lgtmaybe/issues/375)) ([50056c6](https://github.com/MattJColes/lgtmaybe/commit/50056c6f4f666322c4d55a22ab54bb6922e0a594))

## [1.14.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.13.1...lgtmaybe-v1.14.0) (2026-08-13)


### Features

* **engine:** add a spec lens that checks the PR against its committed spec ([#376](https://github.com/MattJColes/lgtmaybe/issues/376)) ([d55e35e](https://github.com/MattJColes/lgtmaybe/commit/d55e35e7ceb7e7681bd8d463e70937b5e76e2c17))


### Bug Fixes

* stop one flaky provider call voiding a whole review round ([#378](https://github.com/MattJColes/lgtmaybe/issues/378)) ([6c59f86](https://github.com/MattJColes/lgtmaybe/commit/6c59f861e87b6e465a25275ed553c25335fb591f))


### Dependencies

* bump the python-dependencies group and unblock pip-audit on aiohttp ([#379](https://github.com/MattJColes/lgtmaybe/issues/379)) ([d296f25](https://github.com/MattJColes/lgtmaybe/commit/d296f252573109fa23a3682c9ef8018cba4a8e0d))

## [1.13.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.13.0...lgtmaybe-v1.13.1) (2026-08-04)


### Bug Fixes

* **github:** render finding confidence as a percentage ([#373](https://github.com/MattJColes/lgtmaybe/issues/373)) ([6b56e0f](https://github.com/MattJColes/lgtmaybe/commit/6b56e0fb513eb779c3b39c5157741db2a33a0b65))

## [1.13.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.12.2...lgtmaybe-v1.13.0) (2026-08-03)


### Features

* **cli:** post partial results when the process is signalled ([#367](https://github.com/MattJColes/lgtmaybe/issues/367)) ([1819896](https://github.com/MattJColes/lgtmaybe/commit/18198965ea30e54928f04b7f798852ddeaa91222))
* **engine:** skip oversized files and more generated artefacts ([#366](https://github.com/MattJColes/lgtmaybe/issues/366)) ([bb03da6](https://github.com/MattJColes/lgtmaybe/commit/bb03da602d6764f96ee5b6221abacb2c73f868f0))


### Bug Fixes

* **providers:** deliver the reasoning budget on OpenRouter, and never drop a param in silence ([#369](https://github.com/MattJColes/lgtmaybe/issues/369)) ([afcc0b8](https://github.com/MattJColes/lgtmaybe/commit/afcc0b89df3bedabf0ba26e7db8afb09d428f88a)), closes [#348](https://github.com/MattJColes/lgtmaybe/issues/348)


### Performance Improvements

* **ci:** start no job for a comment with no slash command ([#365](https://github.com/MattJColes/lgtmaybe/issues/365)) ([e72903d](https://github.com/MattJColes/lgtmaybe/commit/e72903dcbdfc12010b45a3a1bf246f013c744359))
* **engine:** stop splitting a truncation the thinking budget caused ([#368](https://github.com/MattJColes/lgtmaybe/issues/368)) ([85c5258](https://github.com/MattJColes/lgtmaybe/commit/85c52583c9094ae4ee7396e1f35fb34819b3a888))

## [1.12.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.12.1...lgtmaybe-v1.12.2) (2026-08-03)


### Dependencies

* bump litellm in the python-dependencies group ([#363](https://github.com/MattJColes/lgtmaybe/issues/363)) ([d225fcc](https://github.com/MattJColes/lgtmaybe/commit/d225fcc22570eff3c41ecb966eea629cc46937dc))

## [1.12.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.12.0...lgtmaybe-v1.12.1) (2026-08-03)


### Bug Fixes

* **deps:** sync uv.lock with the 1.12.0 version bump ([#340](https://github.com/MattJColes/lgtmaybe/issues/340)) ([b310637](https://github.com/MattJColes/lgtmaybe/commit/b31063763547d0b14da4b8c961b6426fde2c67a0))
* **engine:** exclude diff file headers from the triage line count ([#341](https://github.com/MattJColes/lgtmaybe/issues/341)) ([43965bb](https://github.com/MattJColes/lgtmaybe/commit/43965bb96f6c3a1829ae062eeed1889f07e81134)), closes [#326](https://github.com/MattJColes/lgtmaybe/issues/326)


### Dependencies

* bump the python-dependencies group across 1 directory with 7 updates ([#353](https://github.com/MattJColes/lgtmaybe/issues/353)) ([5c7f220](https://github.com/MattJColes/lgtmaybe/commit/5c7f220b3f39f2e1a0b7baf95b6629501b311dd9))

## [1.12.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.11.1...lgtmaybe-v1.12.0) (2026-08-02)


### Features

* **config:** bound reasoning with reasoning_effort ([#323](https://github.com/MattJColes/lgtmaybe/issues/323)) ([0e0c83c](https://github.com/MattJColes/lgtmaybe/commit/0e0c83c1d44905fb5d311cc06e03cee24d7a1694))

## [1.11.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.11.0...lgtmaybe-v1.11.1) (2026-08-02)


### Bug Fixes

* **engine:** tell the intent lens which files it was not shown ([#321](https://github.com/MattJColes/lgtmaybe/issues/321)) ([cfa8742](https://github.com/MattJColes/lgtmaybe/commit/cfa87423c2ac4ebdb38c81d8c0f1d0e88e2f39b6))

## [1.11.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.10.0...lgtmaybe-v1.11.0) (2026-08-02)


### Features

* **engine:** report reasoning tokens on every provider call ([#319](https://github.com/MattJColes/lgtmaybe/issues/319)) ([24c4645](https://github.com/MattJColes/lgtmaybe/commit/24c4645d8c2a288d5b2c7cc2964327b7d97a93ab))

## [1.10.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.9.1...lgtmaybe-v1.10.0) (2026-08-02)


### Features

* **cli:** flatten the diagram's collapsible blocks for a terminal ([#317](https://github.com/MattJColes/lgtmaybe/issues/317)) ([961738b](https://github.com/MattJColes/lgtmaybe/commit/961738be5db55ac2b1c4acf5ccf06428fc8f3a27))
* **config:** scope review instructions and context to a directory ([#314](https://github.com/MattJColes/lgtmaybe/issues/314)) ([d3f79f1](https://github.com/MattJColes/lgtmaybe/commit/d3f79f1cd62a6307fb6682797b42bb887e3d68fd))
* **diagram:** add a sequence view beside the change flowchart ([#309](https://github.com/MattJColes/lgtmaybe/issues/309)) ([3fe0f87](https://github.com/MattJColes/lgtmaybe/commit/3fe0f87a3c2aa287d8837c07abb204eb6a63d1ec))
* **engine:** let a lens defer once for bounded context ([#316](https://github.com/MattJColes/lgtmaybe/issues/316)) ([008eca7](https://github.com/MattJColes/lgtmaybe/commit/008eca70b2a3f9fc44ffe25e42d403be506d8d1a))
* **github:** show the lens and confidence on posted findings ([#313](https://github.com/MattJColes/lgtmaybe/issues/313)) ([f72d310](https://github.com/MattJColes/lgtmaybe/commit/f72d3109badfaba71ca6c9783cfde8abcb627f00))


### Bug Fixes

* **config:** stop the dogfood cap starving a reasoning model ([#312](https://github.com/MattJColes/lgtmaybe/issues/312)) ([a9e3593](https://github.com/MattJColes/lgtmaybe/commit/a9e3593d21de90cf73338139283eca27a1a81bfb))
* **engine:** split and retry when a call blows the output ceiling ([#315](https://github.com/MattJColes/lgtmaybe/issues/315)) ([dd4b3c9](https://github.com/MattJColes/lgtmaybe/commit/dd4b3c9a8f08ae8176214c6de4eb754dc673e72d))

## [1.9.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.9.0...lgtmaybe-v1.9.1) (2026-07-28)


### Bug Fixes

* **parse:** keep the findings a truncated response finished emitting ([#306](https://github.com/MattJColes/lgtmaybe/issues/306)) ([b8d9193](https://github.com/MattJColes/lgtmaybe/commit/b8d9193b759cb4fd7b728f777dee3a34636f6680))
* **provider:** report a truncated response as truncated, and stop retrying it ([#305](https://github.com/MattJColes/lgtmaybe/issues/305)) ([cadca72](https://github.com/MattJColes/lgtmaybe/commit/cadca72631537c128024e79b072675790acadd13))
* **provider:** survive a rejected response_format on Bedrock and keep --json stdout parseable ([#303](https://github.com/MattJColes/lgtmaybe/issues/303)) ([a11860c](https://github.com/MattJColes/lgtmaybe/commit/a11860c9a1eb99725ba27f53db8bb3197d9d1376))

## [1.9.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.8.1...lgtmaybe-v1.9.0) (2026-07-27)


### Features

* **cli:** report what a local review spent ([#299](https://github.com/MattJColes/lgtmaybe/issues/299)) ([78af30b](https://github.com/MattJColes/lgtmaybe/commit/78af30b3754915e0a7e18604170fd5898235253e))
* **engine:** cap a review's spend with max_review_tokens ([#297](https://github.com/MattJColes/lgtmaybe/issues/297)) ([78987a6](https://github.com/MattJColes/lgtmaybe/commit/78987a60d66afe7b77dda7252306ab8d83717dba))

## [1.8.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.8.0...lgtmaybe-v1.8.1) (2026-07-27)


### Bug Fixes

* bugs found driving the CLI end-to-end across 10 scenarios ([#291](https://github.com/MattJColes/lgtmaybe/issues/291)) ([1a9f0f0](https://github.com/MattJColes/lgtmaybe/commit/1a9f0f03d023c5e0a8e79515f088c57e6e6a6feb))
* **compress:** merge hunks whose context pads overlap ([#290](https://github.com/MattJColes/lgtmaybe/issues/290)) ([6fcb279](https://github.com/MattJColes/lgtmaybe/commit/6fcb279561229905ea6b9ef0b44943b58deb61ee))
* **context:** only pad to a definition that still contains the hunk ([#294](https://github.com/MattJColes/lgtmaybe/issues/294)) ([7cb9129](https://github.com/MattJColes/lgtmaybe/commit/7cb91294e502a7ad5cd0aed422dd2a5e78aec384))
* **identity:** stop asking for branded identity on an event that cannot mint it ([#296](https://github.com/MattJColes/lgtmaybe/issues/296)) ([f4c3bdd](https://github.com/MattJColes/lgtmaybe/commit/f4c3bdd279e6022c42a70328d94dd932fe16509d))
* **prompt:** stop asking lenses to flag our own redaction marker ([#293](https://github.com/MattJColes/lgtmaybe/issues/293)) ([054a4ce](https://github.com/MattJColes/lgtmaybe/commit/054a4ce1f363da2b85f167a673f9f9e5c0dbe7f0))


### Performance Improvements

* **context:** size the enclosing-definition reach against the fixed pad ([#295](https://github.com/MattJColes/lgtmaybe/issues/295)) ([eb586f1](https://github.com/MattJColes/lgtmaybe/commit/eb586f15752be418672ebef868c12d41b3bcb373))

## [1.8.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.7.0...lgtmaybe-v1.8.0) (2026-07-27)


### Features

* **engine:** name the lgtmaybe version alongside the model in posts ([#284](https://github.com/MattJColes/lgtmaybe/issues/284)) ([a295cd8](https://github.com/MattJColes/lgtmaybe/commit/a295cd8309acc5c093d07e7789d3d7ff8547d375))
* **static-analysis:** add mypy to the fusion runner ([#287](https://github.com/MattJColes/lgtmaybe/issues/287)) ([b8f8739](https://github.com/MattJColes/lgtmaybe/commit/b8f8739ebcb061aea096347c5c33d7ab6a00b644))
* **static-analysis:** deterministic scan tools that replace LLM work ([#288](https://github.com/MattJColes/lgtmaybe/issues/288)) ([4eee72c](https://github.com/MattJColes/lgtmaybe/commit/4eee72cc25a312b8f00e136fac54a1fdd263ad77))
* **static-analysis:** semgrep rule pack, ast-grep, osv-scanner, and prompt narrowing ([#289](https://github.com/MattJColes/lgtmaybe/issues/289)) ([1cddf6b](https://github.com/MattJColes/lgtmaybe/commit/1cddf6b6acc28c978154e1408bfd40b3dc886771))


### Bug Fixes

* **prompt:** bind suggestion names to the file being changed ([#286](https://github.com/MattJColes/lgtmaybe/issues/286)) ([7bb2f02](https://github.com/MattJColes/lgtmaybe/commit/7bb2f02ae3df13437b1ceb20a3c59bb8a7310888))

## [1.7.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.6.0...lgtmaybe-v1.7.0) (2026-07-26)


### Features

* **diagnostics:** log the effective timeout's source; stop retrying a refusal ([#271](https://github.com/MattJColes/lgtmaybe/issues/271)) ([ee1e42c](https://github.com/MattJColes/lgtmaybe/commit/ee1e42c850a79e02b670ef1e7a2519b045fc0ee2))
* **provider:** cap generated tokens and fail fast when credit runs out ([#281](https://github.com/MattJColes/lgtmaybe/issues/281)) ([ea84ba4](https://github.com/MattJColes/lgtmaybe/commit/ea84ba4f4a49dcf2dfee1254dd350dc91bddaa42))
* **summary:** stop claiming LGTM while business is still outstanding ([#273](https://github.com/MattJColes/lgtmaybe/issues/273)) ([1b50d93](https://github.com/MattJColes/lgtmaybe/commit/1b50d93530a370b7f0b81469b60b0f48dad5eaae))


### Bug Fixes

* **dedupe:** key re-run dedupe on a prose-free finding identity ([#275](https://github.com/MattJColes/lgtmaybe/issues/275)) ([7ee4eed](https://github.com/MattJColes/lgtmaybe/commit/7ee4eedc7f435648e38d48435b80c045be417ce1))
* **engine:** report a split piece that failed instead of claiming the batch was reviewed ([#279](https://github.com/MattJColes/lgtmaybe/issues/279)) ([8885bbd](https://github.com/MattJColes/lgtmaybe/commit/8885bbdd372485a14e7e48872ca25c374e1ddbd3))
* **posting:** make an incomplete review visible on the PR ([#278](https://github.com/MattJColes/lgtmaybe/issues/278)) ([85f2e7f](https://github.com/MattJColes/lgtmaybe/commit/85f2e7ffd97c9e80757938c72050be88031533ec))
* **providers:** fail a blown wall clock once, and pin the documented timeouts ([#277](https://github.com/MattJColes/lgtmaybe/issues/277)) ([1af7efc](https://github.com/MattJColes/lgtmaybe/commit/1af7efce4a363531d41bd54cfd6c429e36217a5c))
* **workflows:** stop lgtmaybe cancelling its own reviews ([#276](https://github.com/MattJColes/lgtmaybe/issues/276)) ([1ece55e](https://github.com/MattJColes/lgtmaybe/commit/1ece55e414972a99c024cb05bec397b7a639e27c))


### Dependencies

* bump the python-dependencies group and migrate to cdk-nag v3 ([#280](https://github.com/MattJColes/lgtmaybe/issues/280)) ([bfd429b](https://github.com/MattJColes/lgtmaybe/commit/bfd429bfe6bf685b7d7519baff6eed5bcb65a345))

## [1.6.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.5...lgtmaybe-v1.6.0) (2026-07-26)


### Features

* **cache:** widen prompt caching to vertex, zai, and openrouter routes ([#266](https://github.com/MattJColes/lgtmaybe/issues/266)) ([461c34a](https://github.com/MattJColes/lgtmaybe/commit/461c34a918b0da7e191df8f0b648315e057ed363))
* **preset:** four distinct lenses on every provider ([#268](https://github.com/MattJColes/lgtmaybe/issues/268)) ([2d81f5e](https://github.com/MattJColes/lgtmaybe/commit/2d81f5ec7cdf7f87b8d2dfa8ec9e1aee8a64d57a))
* **timeouts:** raise every wall-clock budget so slow calls finish ([#264](https://github.com/MattJColes/lgtmaybe/issues/264)) ([90591f4](https://github.com/MattJColes/lgtmaybe/commit/90591f486c2e0be520459aee6604cd5bd161a477))


### Performance Improvements

* overlap the three serial I/O stages, isolate resolve failures ([#270](https://github.com/MattJColes/lgtmaybe/issues/270)) ([f03c4bf](https://github.com/MattJColes/lgtmaybe/commit/f03c4bf6e0e679bd3a7dbb865ba3f9a5baf8f9ea))


### Documentation

* **preset:** fix the mangled --preset help and sweep the stale call counts ([#269](https://github.com/MattJColes/lgtmaybe/issues/269)) ([44a4776](https://github.com/MattJColes/lgtmaybe/commit/44a47769051e39a3a3a6b6f82b4b0cea4a94f770))

## [1.5.5](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.4...lgtmaybe-v1.5.5) (2026-07-25)


### Bug Fixes

* **homebrew:** trust the tap in the smoke gate instead of disabling the check ([#262](https://github.com/MattJColes/lgtmaybe/issues/262)) ([a22bb02](https://github.com/MattJColes/lgtmaybe/commit/a22bb0227bf70db03d46d2194cfb64a515d8d5b4))

## [1.5.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.3...lgtmaybe-v1.5.4) (2026-07-25)


### Bug Fixes

* **providers:** make the wall-clock timeout clock-authoritative ([#260](https://github.com/MattJColes/lgtmaybe/issues/260)) ([979e0e5](https://github.com/MattJColes/lgtmaybe/commit/979e0e5f3a669f62920964d4401239acad8cc5e6))

## [1.5.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.2...lgtmaybe-v1.5.3) (2026-07-25)


### Bug Fixes

* load broker from flattened Lambda bundle ([#249](https://github.com/MattJColes/lgtmaybe/issues/249)) ([a886683](https://github.com/MattJColes/lgtmaybe/commit/a886683430fc3369499101bbe090ae21dd761ab8))

## [1.5.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.1...lgtmaybe-v1.5.2) (2026-07-25)


### Bug Fixes

* avoid deprecated GitHub App input ([#246](https://github.com/MattJColes/lgtmaybe/issues/246)) ([f97bb01](https://github.com/MattJColes/lgtmaybe/commit/f97bb01d83230717df9da95ce938319983331b84))
* skip Winget update before initial publication ([#248](https://github.com/MattJColes/lgtmaybe/issues/248)) ([72c59fa](https://github.com/MattJColes/lgtmaybe/commit/72c59fa9b1f47e6a1299428be05f85da5af5af25))

## [1.5.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.5.0...lgtmaybe-v1.5.1) (2026-07-25)


### Bug Fixes

* pass GitHub identity timeout by keyword ([#243](https://github.com/MattJColes/lgtmaybe/issues/243)) ([6d9beea](https://github.com/MattJColes/lgtmaybe/commit/6d9beea88fea3bd13428edae70059b757252f477))

## [1.5.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.4.1...lgtmaybe-v1.5.0) (2026-07-25)


### Features

* add public lgtmaybe bot identity ([#239](https://github.com/MattJColes/lgtmaybe/issues/239)) ([8ff8720](https://github.com/MattJColes/lgtmaybe/commit/8ff8720083cc678d8593e3e2424d9080565742a4))
* gate defect findings on failure scenarios ([#238](https://github.com/MattJColes/lgtmaybe/issues/238)) ([ea23a60](https://github.com/MattJColes/lgtmaybe/commit/ea23a609b23266afbc0cf53845f533e3652b9fec))


### Bug Fixes

* harden auxiliary model outputs ([#241](https://github.com/MattJColes/lgtmaybe/issues/241)) ([421c188](https://github.com/MattJColes/lgtmaybe/commit/421c1889c8d8b045dad8206758312a2288264d06))
* prevent bot comments cancelling reviews ([#240](https://github.com/MattJColes/lgtmaybe/issues/240)) ([0eeeee3](https://github.com/MattJColes/lgtmaybe/commit/0eeeee3ef7495c3199bce785fd674fb9743eaaa7))
* upgrade GitHub App token action to v3 ([#237](https://github.com/MattJColes/lgtmaybe/issues/237)) ([8b38186](https://github.com/MattJColes/lgtmaybe/commit/8b38186272590679472759afabe894e2fd13552f))


### Documentation

* expand WinGet installation guidance ([#235](https://github.com/MattJColes/lgtmaybe/issues/235)) ([777163e](https://github.com/MattJColes/lgtmaybe/commit/777163e66ccf98a8d6f09edb18a95059999c97f4))

## [1.4.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.4.0...lgtmaybe-v1.4.1) (2026-07-25)


### Bug Fixes

* generate readable Mermaid flowcharts ([#231](https://github.com/MattJColes/lgtmaybe/issues/231)) ([e85b491](https://github.com/MattJColes/lgtmaybe/commit/e85b4910621005ead0f7e70bd449f421a231d0ab))
* pass repository to release commands ([#232](https://github.com/MattJColes/lgtmaybe/issues/232)) ([1e4c633](https://github.com/MattJColes/lgtmaybe/commit/1e4c633cd9a1e209df484a8cf8833eabd6a3678d))

## [1.4.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.3.0...lgtmaybe-v1.4.0) (2026-07-25)


### Features

* add Windows executable and winget distribution ([cac1339](https://github.com/MattJColes/lgtmaybe/commit/cac1339bf29be2bd595002b8b57cbe277e95bebe))


### Bug Fixes

* harden Windows release workflows ([ee08c9f](https://github.com/MattJColes/lgtmaybe/commit/ee08c9f65333f1da5c73cc2623b16326caca2175))
* support Windows compatibility ([ab7185e](https://github.com/MattJColes/lgtmaybe/commit/ab7185e65431a5f53621168a4b1a89147866af90))


### Documentation

* simplify Marketplace Action setup ([2b9c274](https://github.com/MattJColes/lgtmaybe/commit/2b9c2741a4879befbbed6047e36e925b3d50e685))

## [1.3.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.2.0...lgtmaybe-v1.3.0) (2026-07-25)


### Features

* **diagram:** green-border changed elements; recommend App identity; marketplace assets ([#220](https://github.com/MattJColes/lgtmaybe/issues/220)) ([17700fc](https://github.com/MattJColes/lgtmaybe/commit/17700fc9ba81acd732f9bd55b80d34c8b90ace14))
* **diagram:** light-green relationship lines and labels in C4 diagrams ([#224](https://github.com/MattJColes/lgtmaybe/issues/224)) ([a1c40f5](https://github.com/MattJColes/lgtmaybe/commit/a1c40f5726a7c9439cf2738f17c39c5ea61bcd8b))
* full-screen link and density-aware layout for change diagrams ([4667dc2](https://github.com/MattJColes/lgtmaybe/commit/4667dc20b9212f221cd70dc3c504f4061978d5a0))
* generous timeout defaults for slow providers and auto diagrams by default ([18707a5](https://github.com/MattJColes/lgtmaybe/commit/18707a5b51476a5634d19a06a109b23adddbfeab))
* raise the direct-cloud timeout default to 300s ([e656b32](https://github.com/MattJColes/lgtmaybe/commit/e656b329600066ad152ba3624f842e44717baca7))


### Bug Fixes

* **diagram:** loosen C4 layout and brighten rel styling for dark mode ([#221](https://github.com/MattJColes/lgtmaybe/issues/221)) ([00116a6](https://github.com/MattJColes/lgtmaybe/commit/00116a6c20f6962e31f0be1c6fff126fef077d96))


### Documentation

* link the Marketplace listing and feature the branded screenshots ([#223](https://github.com/MattJColes/lgtmaybe/issues/223)) ([ddb39ec](https://github.com/MattJColes/lgtmaybe/commit/ddb39ecd4d1228f104d3351538f29ec0b09d4e74))

## [1.2.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.1.0...lgtmaybe-v1.2.0) (2026-07-25)


### Features

* answer author replies in review finding threads ([#217](https://github.com/MattJColes/lgtmaybe/issues/217)) ([3ecf858](https://github.com/MattJColes/lgtmaybe/commit/3ecf85860b1a6c79217f50bdc70526d30633ea6d))
* gate merges on findings via a GitHub Check Run ([#214](https://github.com/MattJColes/lgtmaybe/issues/214)) ([4cc2604](https://github.com/MattJColes/lgtmaybe/commit/4cc2604754984cab990bbb3841f818be1fff7c27))
* parallelise correctness review ([#210](https://github.com/MattJColes/lgtmaybe/issues/210)) ([f63e0ec](https://github.com/MattJColes/lgtmaybe/commit/f63e0ec8e9dc62831671051fb7f79e2fd71962c1))
* suppress findings downvoted with thumbs-down reactions ([#213](https://github.com/MattJColes/lgtmaybe/issues/213)) ([fbbebce](https://github.com/MattJColes/lgtmaybe/commit/fbbebced80e16b97169b9dcda11f2004f9784578))
* write reviews in a configurable language ([#215](https://github.com/MattJColes/lgtmaybe/issues/215)) ([23abe0a](https://github.com/MattJColes/lgtmaybe/commit/23abe0a45d3c8e0f0e8c9db9da93a2c18ea3593f))


### Bug Fixes

* **diagram:** keep C4 relationship lines readable in GitHub dark mode ([#216](https://github.com/MattJColes/lgtmaybe/issues/216)) ([317ce54](https://github.com/MattJColes/lgtmaybe/commit/317ce54f5a3b637a5c5927a3a2cdfcfd2c4ee8dc))
* harden review pipeline against watermark, expansion, and redaction bugs ([#212](https://github.com/MattJColes/lgtmaybe/issues/212)) ([f03e076](https://github.com/MattJColes/lgtmaybe/commit/f03e0761a7ec49a96bbda61b644423cbf7d51fe8))


### Documentation

* move docs site to lgtmaybe.coles.codes ([#218](https://github.com/MattJColes/lgtmaybe/issues/218)) ([65960fc](https://github.com/MattJColes/lgtmaybe/commit/65960fc2a6b5160036047c67feae3f5d44d4207b))

## [1.1.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v1.0.0...lgtmaybe-v1.1.0) (2026-07-24)


### Features

* **diff:** skip generated llms.txt/llms-full.txt files in review ([#202](https://github.com/MattJColes/lgtmaybe/issues/202)) ([b06086c](https://github.com/MattJColes/lgtmaybe/commit/b06086c23279bfd256b9e7de1ab3500f11c45474))
* enable diagrams in starter workflows ([#204](https://github.com/MattJColes/lgtmaybe/issues/204)) ([157c47d](https://github.com/MattJColes/lgtmaybe/commit/157c47dfdca040529b08bc48591be7fbdfe00ff5))


### Bug Fixes

* align action with v1 release ([#209](https://github.com/MattJColes/lgtmaybe/issues/209)) ([46e94b5](https://github.com/MattJColes/lgtmaybe/commit/46e94b518d46a31c969ba5e0623c84e32bb593d1))
* bound default review runtime ([#208](https://github.com/MattJColes/lgtmaybe/issues/208)) ([d21e4e8](https://github.com/MattJColes/lgtmaybe/commit/d21e4e8f262b809fbf75bbd4469178aaa8312519))


### Documentation

* add Google Search Console verification file ([#201](https://github.com/MattJColes/lgtmaybe/issues/201)) ([d20b6d3](https://github.com/MattJColes/lgtmaybe/commit/d20b6d31b308dd924e8b2f117e826f2f0ed94d46))
* clarify Marketplace provider setup ([#206](https://github.com/MattJColes/lgtmaybe/issues/206)) ([089e74f](https://github.com/MattJColes/lgtmaybe/commit/089e74ff209e4043f1b7c394b191eccbb190dcdf))
* improve homepage feature showcase ([#207](https://github.com/MattJColes/lgtmaybe/issues/207)) ([ab9984f](https://github.com/MattJColes/lgtmaybe/commit/ab9984f9ae3f4651425f9d769f3717f8e6716cb4))
* show change diagram on homepage ([#205](https://github.com/MattJColes/lgtmaybe/issues/205)) ([64f58f7](https://github.com/MattJColes/lgtmaybe/commit/64f58f7d5fdebdf2ff7b9e6ab8096d38128a7064))

## [1.0.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.13.1...lgtmaybe-v1.0.0) (2026-07-24)


### Features

* **action:** post reviews as a GitHub App via app_id/app_private_key inputs ([#197](https://github.com/MattJColes/lgtmaybe/issues/197)) ([88ec1e4](https://github.com/MattJColes/lgtmaybe/commit/88ec1e4e03284a28c2e8e97ccd00f98447178a41))


### Documentation

* optimise the docs site for SEO and LLM crawlers ([#200](https://github.com/MattJColes/lgtmaybe/issues/200)) ([d46078f](https://github.com/MattJColes/lgtmaybe/commit/d46078f18ebd97eedfa33b6f01e0d45f4eed32f2))

## [0.13.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.13.0...lgtmaybe-v0.13.1) (2026-07-24)


### Documentation

* accuracy pass, Mermaid diagrams, and a light-stroke header logo ([#194](https://github.com/MattJColes/lgtmaybe/issues/194)) ([394ea3a](https://github.com/MattJColes/lgtmaybe/commit/394ea3ac65bac035b4a751acb52c4c6a075bfa07))

## [0.13.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.12.2...lgtmaybe-v0.13.0) (2026-07-24)


### Features

* C4-style change diagram (/diagram, auto_diagram, lgtmaybe diagram) ([#191](https://github.com/MattJColes/lgtmaybe/issues/191)) ([4d99649](https://github.com/MattJColes/lgtmaybe/commit/4d996493d73d38a9be5dfb79f849c2177e3928c7))

## [0.12.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.12.1...lgtmaybe-v0.12.2) (2026-07-22)


### Bug Fixes

* **homebrew:** prefer wheels so litellm &gt;=1.92 sdist never builds in the sandbox ([#189](https://github.com/MattJColes/lgtmaybe/issues/189)) ([df6e7e1](https://github.com/MattJColes/lgtmaybe/commit/df6e7e1cc417bce46f8cb0823315b7af31df37b8))


### Dependencies

* bump the python-dependencies group with 6 updates ([#187](https://github.com/MattJColes/lgtmaybe/issues/187)) ([5615a79](https://github.com/MattJColes/lgtmaybe/commit/5615a792c64c760e88cb230aef73aac4b5335197))

## [0.12.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.12.0...lgtmaybe-v0.12.1) (2026-07-17)


### Performance Improvements

* cut redundant work in the pipeline and trim prompt token waste ([#185](https://github.com/MattJColes/lgtmaybe/issues/185)) ([c2ebd97](https://github.com/MattJColes/lgtmaybe/commit/c2ebd970301cfff63335c1ac4be0d39156d06084))

## [0.12.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.11.0...lgtmaybe-v0.12.0) (2026-07-17)


### Features

* add openspec living specs anchored to code with ast-grep ([#178](https://github.com/MattJColes/lgtmaybe/issues/178)) ([b61813f](https://github.com/MattJColes/lgtmaybe/commit/b61813fd274240b54d36460a3642422d38c0a2cf))


### Bug Fixes

* **deps:** cap litellm below 1.92 on Python 3.14 ([#181](https://github.com/MattJColes/lgtmaybe/issues/181)) ([0add942](https://github.com/MattJColes/lgtmaybe/commit/0add942b9a7accbc129b88208df97dfdbc59e50a))


### Dependencies

* bump the python-dependencies group with 5 updates ([#180](https://github.com/MattJColes/lgtmaybe/issues/180)) ([33d8ba0](https://github.com/MattJColes/lgtmaybe/commit/33d8ba0495bbc13d98cb730a9d3857a1dde04687))


### Documentation

* make the docs read more human and easier ([#183](https://github.com/MattJColes/lgtmaybe/issues/183)) ([137fb4a](https://github.com/MattJColes/lgtmaybe/commit/137fb4a49ab325819b6cac4be6f3af59119835ce))
* product spec for simplifying end-user CLI configuration ([#182](https://github.com/MattJColes/lgtmaybe/issues/182)) ([25f6979](https://github.com/MattJColes/lgtmaybe/commit/25f6979e0a25c8429d0b3b2aa771eedaf4b7b088))

## [0.11.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.10.0...lgtmaybe-v0.11.0) (2026-07-06)


### Features

* **cli:** add help command with usage examples ([#177](https://github.com/MattJColes/lgtmaybe/issues/177)) ([beac277](https://github.com/MattJColes/lgtmaybe/commit/beac277149225a0f9170109bf7e494bed0635d50))


### Bug Fixes

* **evals:** disable the review deadline in eval runs + one-command preset A/B ([#175](https://github.com/MattJColes/lgtmaybe/issues/175)) ([934b309](https://github.com/MattJColes/lgtmaybe/commit/934b309ed338fa3ddea152c19299bdffbe1707bf))

## [0.10.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.9.2...lgtmaybe-v0.10.0) (2026-07-06)


### ⚠ BREAKING CHANGES

* **engine:** reviews now run the fast preset by default — all nine lenses covered in four grouped model calls (~half the calls and wall time), trading some recall on the softer lenses (performance, complexity, ponytail, deprecation, tests, documentation). Set preset: full (or --preset full / the Action's preset input) to restore the previous one-call-per-lens behaviour.

### Features

* **engine:** first-class structured describe + opt-in auto-describe ([#171](https://github.com/MattJColes/lgtmaybe/issues/171)) ([35f1b08](https://github.com/MattJColes/lgtmaybe/commit/35f1b0872bada212232a69dd32e85d44e7b5de20))
* **engine:** function-boundary context, per-tool lint floors, eval A/B coverage ([#173](https://github.com/MattJColes/lgtmaybe/issues/173)) ([684acf1](https://github.com/MattJColes/lgtmaybe/commit/684acf1e2307c926a743f3a2ca53a4031011744b))
* **engine:** review-effort/risk labels + declarative finding rules ([#172](https://github.com/MattJColes/lgtmaybe/issues/172)) ([1414322](https://github.com/MattJColes/lgtmaybe/commit/14143221e8cec7037617902e154fa96d04e77769))
* **engine:** static-analysis fusion — deterministic linters ground the review ([#169](https://github.com/MattJColes/lgtmaybe/issues/169)) ([48d6ecf](https://github.com/MattJColes/lgtmaybe/commit/48d6ecff8bd5195752ad0b9267ee25db8d6403a7))
* **engine:** two-stage triage routing behind a security floor ([#170](https://github.com/MattJColes/lgtmaybe/issues/170)) ([00966fe](https://github.com/MattJColes/lgtmaybe/commit/00966feb9052dffcd6091303bbd91693cd424d71))
* **github:** commit-scoped incremental review on synchronize pushes ([#168](https://github.com/MattJColes/lgtmaybe/issues/168)) ([f16f915](https://github.com/MattJColes/lgtmaybe/commit/f16f91579d6aac9dbe8b4556a133a3126b8210c0))
* prompt caching + audit-driven review improvements ([#166](https://github.com/MattJColes/lgtmaybe/issues/166)) ([95acc2b](https://github.com/MattJColes/lgtmaybe/commit/95acc2b63aaa8062acaca603023492ad75bec90c))


### Performance Improvements

* **engine:** cut review wall time — global fan-out pool, cached diff prefix, fast preset, deadlines ([#174](https://github.com/MattJColes/lgtmaybe/issues/174)) ([853917a](https://github.com/MattJColes/lgtmaybe/commit/853917a7c45c4450e379ede033cfd04ddfdf490b))


### Dependencies

* bump the python-dependencies group across 1 directory with 3 updates ([#164](https://github.com/MattJColes/lgtmaybe/issues/164)) ([bb83a4f](https://github.com/MattJColes/lgtmaybe/commit/bb83a4f2973791d3cdb5c04ee5a87431e7b7ef9f))

## [0.9.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.9.1...lgtmaybe-v0.9.2) (2026-07-01)


### Bug Fixes

* **provider:** fail fast on expired cloud credentials ([#162](https://github.com/MattJColes/lgtmaybe/issues/162)) ([c56fa7d](https://github.com/MattJColes/lgtmaybe/commit/c56fa7d39a8468127b55c9288926befa9d5c9eb8))

## [0.9.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.9.0...lgtmaybe-v0.9.1) (2026-07-01)


### Documentation

* streamline install + local-model guides ([#160](https://github.com/MattJColes/lgtmaybe/issues/160)) ([6425ad3](https://github.com/MattJColes/lgtmaybe/commit/6425ad30e2adc866fb5001d4a8a0c3ae791ecea4))

## [0.9.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.8.2...lgtmaybe-v0.9.0) (2026-06-30)


### Features

* **homebrew:** install lgtmaybe + deps from PyPI wheels (preserve_rpath) ([#157](https://github.com/MattJColes/lgtmaybe/issues/157)) ([fe10d12](https://github.com/MattJColes/lgtmaybe/commit/fe10d12810a37e057f743a0bbbb0699c6fc87173))

## [0.8.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.8.1...lgtmaybe-v0.8.2) (2026-06-30)


### Documentation

* **homebrew:** document the required `brew trust` step for the tap ([#155](https://github.com/MattJColes/lgtmaybe/issues/155)) ([5099cd3](https://github.com/MattJColes/lgtmaybe/commit/5099cd324247303263c6293e201a7c6a6e21a7dc))

## [0.8.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.8.0...lgtmaybe-v0.8.1) (2026-06-30)


### Bug Fixes

* **homebrew:** make the tap actually publish (path, tap registration, first-publish commit) ([#154](https://github.com/MattJColes/lgtmaybe/issues/154)) ([4e71803](https://github.com/MattJColes/lgtmaybe/commit/4e718030197ec091367bc2fbec8e738b623818b6))
* **homebrew:** make the tap publish reliably on release ([#152](https://github.com/MattJColes/lgtmaybe/issues/152)) ([b46619b](https://github.com/MattJColes/lgtmaybe/commit/b46619bc42a2e48d973b79d7977d0ad1f5a10dac))

## [0.8.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.7.2...lgtmaybe-v0.8.0) (2026-06-30)


### Features

* add Homebrew install support ([#143](https://github.com/MattJColes/lgtmaybe/issues/143)) ([e4b9e1b](https://github.com/MattJColes/lgtmaybe/commit/e4b9e1b357e4edc3c40b0635f8926cc98edbcf7e))
* resolve cross-file symbols with ast-grep during reflection ([#144](https://github.com/MattJColes/lgtmaybe/issues/144)) ([0ad9cdf](https://github.com/MattJColes/lgtmaybe/commit/0ad9cdf91a2f05fab716beb469a63e2ca4093779))


### Bug Fixes

* surface clear errors for malformed payloads and tiny reflect budgets ([#148](https://github.com/MattJColes/lgtmaybe/issues/148)) ([dad6e7a](https://github.com/MattJColes/lgtmaybe/commit/dad6e7a61300a192104f376c9b1eafb4f457c0da))


### Documentation

* align end-user docs with the codebase ([#146](https://github.com/MattJColes/lgtmaybe/issues/146)) ([fd7bf94](https://github.com/MattJColes/lgtmaybe/commit/fd7bf94e3ea9780f699dbfae8f31f42a179e8e25))
* optimise documentation for SEO and LLM crawlers ([#147](https://github.com/MattJColes/lgtmaybe/issues/147)) ([b881877](https://github.com/MattJColes/lgtmaybe/commit/b881877b3192964c71a9866e7070ecf3ceb5fed6))

## [0.7.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.7.1...lgtmaybe-v0.7.2) (2026-06-30)


### Documentation

* add how-to contents, default examples to Sonnet, and support Python 3.11 ([#141](https://github.com/MattJColes/lgtmaybe/issues/141)) ([a79bb12](https://github.com/MattJColes/lgtmaybe/commit/a79bb122a5dbcfc4bdad02dde131138cbec7dbc0))

## [0.7.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.7.0...lgtmaybe-v0.7.1) (2026-06-30)


### Dependencies

* bump the python-dependencies group with 5 updates ([#139](https://github.com/MattJColes/lgtmaybe/issues/139)) ([8b03a49](https://github.com/MattJColes/lgtmaybe/commit/8b03a493b2ee9fa73e12ddd83840f57e3f3d3025))

## [0.7.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.6.2...lgtmaybe-v0.7.0) (2026-06-24)


### Features

* cut false positives from real-project feedback (prompts, grounded reflection, retrieval, benchmark) ([#136](https://github.com/MattJColes/lgtmaybe/issues/136)) ([e98eddf](https://github.com/MattJColes/lgtmaybe/commit/e98eddf56c98b0e90129cd3fd3b5dc7579c8f954))

## [0.6.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.6.1...lgtmaybe-v0.6.2) (2026-06-23)


### Documentation

* add per-provider how-to guides and reframe the OpenAI-compatible guide ([#133](https://github.com/MattJColes/lgtmaybe/issues/133)) ([14c5470](https://github.com/MattJColes/lgtmaybe/commit/14c5470c56e53bfdf9b1ae279641a98d397bb30a))

## [0.6.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.6.0...lgtmaybe-v0.6.1) (2026-06-23)


### Bug Fixes

* **diffparse:** ignore "No newline at end of file" markers when anchoring ([#128](https://github.com/MattJColes/lgtmaybe/issues/128)) ([94a03e3](https://github.com/MattJColes/lgtmaybe/commit/94a03e3a8f44172a3d72197eb6f5e474d7a97c05))
* **github:** defang triple-backticks in finding title and body ([#132](https://github.com/MattJColes/lgtmaybe/issues/132)) ([0496939](https://github.com/MattJColes/lgtmaybe/commit/0496939f530044699f752a5c98c4f9bed2effe73))
* **models:** coerce model severity case so mixed-case findings aren't dropped ([#131](https://github.com/MattJColes/lgtmaybe/issues/131)) ([82c9078](https://github.com/MattJColes/lgtmaybe/commit/82c9078b02b625de36ccc5c575863beea02234a3))
* **redact:** bound scheme length to stop quadratic connection-string match ([#130](https://github.com/MattJColes/lgtmaybe/issues/130)) ([4701287](https://github.com/MattJColes/lgtmaybe/commit/4701287f518acc8635aac6e296dfd0199d97ed17))


### Documentation

* correct stale defaults, dedupe key, and release/redaction descriptions ([#127](https://github.com/MattJColes/lgtmaybe/issues/127)) ([266137f](https://github.com/MattJColes/lgtmaybe/commit/266137fe4819b4c18f4e744cf906462ef40b14aa))

## [0.6.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.5.0...lgtmaybe-v0.6.0) (2026-06-23)


### Features

* **providers:** add first-class zai (GLM / Zhipu AI) provider ([#125](https://github.com/MattJColes/lgtmaybe/issues/125)) ([f103e4f](https://github.com/MattJColes/lgtmaybe/commit/f103e4f1571173dae90eeec201de4d1211f35b30))

## [0.5.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.4.1...lgtmaybe-v0.5.0) (2026-06-23)


### Features

* **engine:** collapse same-location findings regardless of title wording ([#123](https://github.com/MattJColes/lgtmaybe/issues/123)) ([bfd2031](https://github.com/MattJColes/lgtmaybe/commit/bfd2031fe0c15104381c12bec97ca4cd2e14c3b6))

## [0.4.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.4.0...lgtmaybe-v0.4.1) (2026-06-22)


### Bug Fixes

* **evals:** resolve credentials so the harness runs keyless local endpoints ([#121](https://github.com/MattJColes/lgtmaybe/issues/121)) ([cfd840a](https://github.com/MattJColes/lgtmaybe/commit/cfd840ad48f1bc57abdcbd22f24721d0fcf2b719))
* keep parsing past a non-finding JSON object in model output ([#119](https://github.com/MattJColes/lgtmaybe/issues/119)) ([8296fde](https://github.com/MattJColes/lgtmaybe/commit/8296fdee73aef94c96915d55fe1814ca222ce442))
* recover empty structured-output responses from local gateways ([#118](https://github.com/MattJColes/lgtmaybe/issues/118)) ([5b70a04](https://github.com/MattJColes/lgtmaybe/commit/5b70a048a56e02e0f24a5f84583e2e71fbfc8aa6))


### Documentation

* correct the "review incomplete" error string in the ollama guide ([#120](https://github.com/MattJColes/lgtmaybe/issues/120)) ([1ae700b](https://github.com/MattJColes/lgtmaybe/commit/1ae700b7ca6af611271d81ee4b7e05a8027b8ba5))

## [0.4.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.3.3...lgtmaybe-v0.4.0) (2026-06-22)


### Features

* cut weak-model false positives with confidence gates ([#115](https://github.com/MattJColes/lgtmaybe/issues/115)) ([1911edc](https://github.com/MattJColes/lgtmaybe/commit/1911edc02c5ce1a32ad8bdbced3c6b2e975b0ad6))


### Bug Fixes

* **e2e:** use llama.cpp -hf quant tag instead of filename ([#117](https://github.com/MattJColes/lgtmaybe/issues/117)) ([c5b279f](https://github.com/MattJColes/lgtmaybe/commit/c5b279f451c3f9af994f8afe20fe4b5fe76a3f0a))


### Dependencies

* bump the python-dependencies group with 5 updates ([#114](https://github.com/MattJColes/lgtmaybe/issues/114)) ([a81be06](https://github.com/MattJColes/lgtmaybe/commit/a81be069d074a928ca2af126773975e6669590ed))

## [0.3.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.3.2...lgtmaybe-v0.3.3) (2026-06-19)


### Documentation

* correct stale claims across the docs tree ([#112](https://github.com/MattJColes/lgtmaybe/issues/112)) ([cbc0bba](https://github.com/MattJColes/lgtmaybe/commit/cbc0bba2b111765dd6a7520b1014f6a0825c209b))
* document codebase humility and eval false-positive scoring ([#109](https://github.com/MattJColes/lgtmaybe/issues/109)) ([ad42254](https://github.com/MattJColes/lgtmaybe/commit/ad422544116ea9abcff30ad9a83b9b219619d331))

## [0.3.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.3.1...lgtmaybe-v0.3.2) (2026-06-19)


### Bug Fixes

* robustly parse findings JSON from gateways without JSON mode ([#105](https://github.com/MattJColes/lgtmaybe/issues/105)) ([f84fd77](https://github.com/MattJColes/lgtmaybe/commit/f84fd774e4602bd0425526e56f031983774756e1))

## [0.3.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.3.0...lgtmaybe-v0.3.1) (2026-06-17)


### Bug Fixes

* reframe demoted-findings body section for customers ([#102](https://github.com/MattJColes/lgtmaybe/issues/102)) ([f296911](https://github.com/MattJColes/lgtmaybe/commit/f296911de5a91b54a04fc0174dbc08aeed20daa8))

## [0.3.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.2.1...lgtmaybe-v0.3.0) (2026-06-17)


### Features

* deterministically anchor findings to the lines they describe ([#100](https://github.com/MattJColes/lgtmaybe/issues/100)) ([0cee324](https://github.com/MattJColes/lgtmaybe/commit/0cee324b67bf1672a411dd76f31a8035a7ba2cc9))

## [0.2.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.2.0...lgtmaybe-v0.2.1) (2026-06-16)


### Bug Fixes

* anchor inline comments by line+side, not deprecated position ([#97](https://github.com/MattJColes/lgtmaybe/issues/97)) ([621a030](https://github.com/MattJColes/lgtmaybe/commit/621a030c0890ccef170242a781f353e8aaa2e199))

## [0.2.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.11...lgtmaybe-v0.2.0) (2026-06-16)


### Features

* add curated opt-in lens packs and inspired-by attribution ([#91](https://github.com/MattJColes/lgtmaybe/issues/91)) ([b75e82d](https://github.com/MattJColes/lgtmaybe/commit/b75e82d04128e7b24b686c54c8f7d31f85b881e9))
* recursive (RLM) hunk-walk by default, with opt-out and an A/B benchmark ([#95](https://github.com/MattJColes/lgtmaybe/issues/95)) ([d855190](https://github.com/MattJColes/lgtmaybe/commit/d8551906bd3210b7164f06ca4d135054aa831dbe))

## [0.1.11](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.10...lgtmaybe-v0.1.11) (2026-06-16)


### Bug Fixes

* fail fast on permanent provider errors and bound the lens fan-out ([#92](https://github.com/MattJColes/lgtmaybe/issues/92)) ([0da9be0](https://github.com/MattJColes/lgtmaybe/commit/0da9be063f6fc4a49662b60c34490f5b4f8b00c8))

## [0.1.10](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.9...lgtmaybe-v0.1.10) (2026-06-15)


### Features

* **engine:** log per-lens progress so a running Action shows it's not stuck ([#87](https://github.com/MattJColes/lgtmaybe/issues/87)) ([8f821e2](https://github.com/MattJColes/lgtmaybe/commit/8f821e20a1a93ae73b92fb3b24e69ce856fe2cda))

## [0.1.9](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.8...lgtmaybe-v0.1.9) (2026-06-15)


### Bug Fixes

* make the model emit code in `suggestion`, prose in `body` ([#83](https://github.com/MattJColes/lgtmaybe/issues/83)) ([f2c5697](https://github.com/MattJColes/lgtmaybe/commit/f2c5697a5e2b93c91c31399048a1ec36847d74a9))

## [0.1.8](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.7...lgtmaybe-v0.1.8) (2026-06-15)


### Bug Fixes

* **deps:** bump aiohttp to 3.14.1 for CVE fixes ([#86](https://github.com/MattJColes/lgtmaybe/issues/86)) ([542525e](https://github.com/MattJColes/lgtmaybe/commit/542525e7e91bb9fbbac1b7127232e0bb9d219d4f))
* retry without temperature when a model rejects the value ([#84](https://github.com/MattJColes/lgtmaybe/issues/84)) ([a79e91c](https://github.com/MattJColes/lgtmaybe/commit/a79e91cb5dd20e5e3e08acdfc7efec5e4ee88220))

## [0.1.7](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.6...lgtmaybe-v0.1.7) (2026-06-15)


### Features

* add built-in ponytail lens (lazy senior dev / write less code) ([666eb3e](https://github.com/MattJColes/lgtmaybe/commit/666eb3ef234efe6877fe69566d1d66f98bcf116f))
* add openai-compatible provider for custom OpenAI /v1 endpoints ([a83c345](https://github.com/MattJColes/lgtmaybe/commit/a83c345be9792c0a30f5b44aa35142aa8893b90f))
* **evals:** add RLM-style recursive hunk-walking spike ([4cb5fb7](https://github.com/MattJColes/lgtmaybe/commit/4cb5fb77cd7083c1822f2763e2d5cde0bd62ce0e))
* give openai-compatible the long local-server timeout default ([b223e01](https://github.com/MattJColes/lgtmaybe/commit/b223e016f4674d0632e6b5bdf8201408d1452079))
* support user-defined review lenses (BYO skills) ([831683b](https://github.com/MattJColes/lgtmaybe/commit/831683b993817e8f2ea62afe24074eb7af8933b0))


### Documentation

* add FOSS roadmap explainer with community open questions ([28f01c6](https://github.com/MattJColes/lgtmaybe/commit/28f01c626d2149a20354f94ad70365a06830f427))
* **ollama:** recommend Qwen3.6-27B with RAM-based sizing guidance ([ed410b3](https://github.com/MattJColes/lgtmaybe/commit/ed410b310b8762d6020b88301991bb15d06a7846))
* remove the FOSS roadmap explainer ([9964fc1](https://github.com/MattJColes/lgtmaybe/commit/9964fc1b404acf64de51961de32b4a90a291fba2))

## [0.1.6](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.5...lgtmaybe-v0.1.6) (2026-06-14)


### Dependencies

* bump the python-dependencies group with 3 updates ([5c376bf](https://github.com/MattJColes/lgtmaybe/commit/5c376bf52a8ba45d8cd61ae8aff8b4beea08bd4e))


### Documentation

* **bedrock:** require both inference-profile and foundation-model ARNs in IAM policy ([4b34f97](https://github.com/MattJColes/lgtmaybe/commit/4b34f975b76443bcad25e6381de6f1a0357b269e))

## [0.1.5](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.4...lgtmaybe-v0.1.5) (2026-06-14)


### Performance Improvements

* **e2e:** single 9B local model + cached, single-fixture ollama run ([64e49f9](https://github.com/MattJColes/lgtmaybe/commit/64e49f9a0b06549c80b220afaeb7630a66873fb3))


### Documentation

* **bedrock:** clarify valid model ids and inference profiles ([4ca94fd](https://github.com/MattJColes/lgtmaybe/commit/4ca94fd0f623710b5ff45304ed0e9994318499e0))
* **bedrock:** clarify valid model ids and inference profiles ([417e64c](https://github.com/MattJColes/lgtmaybe/commit/417e64caf65650be9a80bb5f0f0e33eb910b5477))

## [0.1.4](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.3...lgtmaybe-v0.1.4) (2026-06-14)


### Bug Fixes

* bundle boto3 + google-auth so keyless Bedrock and Vertex work ([7da1070](https://github.com/MattJColes/lgtmaybe/commit/7da1070f38ee67b1f85986ec952529e8267ecb6c))


### Documentation

* bump actions/checkout to v6 in docs and README ([0d195e0](https://github.com/MattJColes/lgtmaybe/commit/0d195e062d05529a8910d11a03eca1f165b0980c))

## [0.1.3](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.2...lgtmaybe-v0.1.3) (2026-06-14)


### Bug Fixes

* **provider:** drop model-unsupported params instead of failing the review ([ff1bf3b](https://github.com/MattJColes/lgtmaybe/commit/ff1bf3b6b8af670b5729dbb4d225d96e6aec5c91))

## [0.1.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.1...lgtmaybe-v0.1.2) (2026-06-14)


### Bug Fixes

* **e2e:** pool eval recall across fixtures so a one-finding miss can'… ([f39eb66](https://github.com/MattJColes/lgtmaybe/commit/f39eb6657297dcb64febefb45ecd4c0c03c15f37))

## [0.1.1](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.1.0...lgtmaybe-v0.1.1) (2026-06-14)


### Features

* add performance and complexity review lenses ([73d99ee](https://github.com/MattJColes/lgtmaybe/commit/73d99ee2f72210717c96da951db0445b2e14f32a))
* **cli:** add --uncommitted flag for reviewing only working-tree edits ([8ce1cc0](https://github.com/MattJColes/lgtmaybe/commit/8ce1cc0ac98dc26559e0538a433e21faa456682d))
* **e2e:** real ollama CI run on a large multi-file diff + tunable context/timeout knobs ([62733a2](https://github.com/MattJColes/lgtmaybe/commit/62733a2f78bc178ac2e746646f3e9b6ea224adc3))
* **engine:** add intent lens and broaden review-prompt coverage ([dc4b20b](https://github.com/MattJColes/lgtmaybe/commit/dc4b20b6a4353180b99e11b124f98e0ab70f6347))
* gate example review workflows to trusted authors ([ac61548](https://github.com/MattJColes/lgtmaybe/commit/ac61548196423a0212afb8c00bac8feceaf35e83))
* gate example review workflows to trusted authors ([75a3dca](https://github.com/MattJColes/lgtmaybe/commit/75a3dcaf403e50142c52d9e78ca95609132013c1))
* intent lens, broader scan prompts, and remote-primary-branch CLI comparison ([321abbc](https://github.com/MattJColes/lgtmaybe/commit/321abbc936225bf57d61bfb60501ceab794ad4c9))
* name provider+model and scope review marker per provider ([ae2dc92](https://github.com/MattJColes/lgtmaybe/commit/ae2dc92c83a7bc4140e4a32e9d981f8133e261ba))
* name provider+model and scope review marker per provider ([568d863](https://github.com/MattJColes/lgtmaybe/commit/568d863c201092901673c4349fecfce5171807d8))


### Bug Fixes

* align provider connector docs with the code (+ fix local Vertex/Bedrock cred detection) ([c480f1a](https://github.com/MattJColes/lgtmaybe/commit/c480f1a42bcbbed136251970fcedf8a7f874f2d8))
* **cli:** compare local reviews to the remote primary branch ([5b06c7b](https://github.com/MattJColes/lgtmaybe/commit/5b06c7b35588938131838a8d4a889e217b7aa66a))
* **credentials:** recognize ADC, VERTEXAI_PROJECT, and ~/.aws as ambient creds ([5f30117](https://github.com/MattJColes/lgtmaybe/commit/5f301175e3c0a43aed7ed9d5798ab62a52927c0f))
* drop PyPI job from reusable release.yml (moved inline) ([35bdf26](https://github.com/MattJColes/lgtmaybe/commit/35bdf26f9ffdc54e4f0424c7270e562c4aea27a4))
* **e2e:** use qwen3:1.7b + --no-reflect so the ollama recall bar is reachable ([28593f4](https://github.com/MattJColes/lgtmaybe/commit/28593f4bac1d638e861e1506340f33b656665722))
* **github:** follow pagination when locating the existing review ([e61b2ea](https://github.com/MattJColes/lgtmaybe/commit/e61b2ea18729f7f7c86c7ccc3a7e0b098878956b))
* **github:** paginate the existing-review lookup, plus code-quality pass fixes ([39f632f](https://github.com/MattJColes/lgtmaybe/commit/39f632f8aecce2e728ad28c6dfc5767cb731c763))
* inline PyPI publish for trusted publishing ([95cc3af](https://github.com/MattJColes/lgtmaybe/commit/95cc3af7e28aa5c0c627f7ff20b94889e7b32123))
* inline PyPI publish so trusted publishing matches release-please.yml ([da31c0f](https://github.com/MattJColes/lgtmaybe/commit/da31c0f35efb2ac1e6546c0acf02668ac1577398))
* **ollama:** raise default num_ctx to 32768 and tighten e2e recall floor ([1095d78](https://github.com/MattJColes/lgtmaybe/commit/1095d78b4dd7a00168a654b4db61c6bb62d33d18))
* **security:** broaden redaction, case-fold injection markers, escape suggestion fences ([02a0cfa](https://github.com/MattJColes/lgtmaybe/commit/02a0cfae963c1445ed962feef0365a99fcd42155))
* **security:** broaden redaction, case-fold injection markers, escape suggestion fences ([b00e2b4](https://github.com/MattJColes/lgtmaybe/commit/b00e2b4dda7ce7ad2ff5b1afdb7a2303b15ae7b0))
* surface the real provider error on a failed review ([c264111](https://github.com/MattJColes/lgtmaybe/commit/c264111e5a9c6578df2e986227f94e9c78ef75e2))
* surface the real provider error on a failed review ([6d166aa](https://github.com/MattJColes/lgtmaybe/commit/6d166aa8cda4918baae0fd2fd7077615c46a90b2))


### Performance Improvements

* avoid redundant PR re-fetch and cache prompt/tokenizer builds ([89842a7](https://github.com/MattJColes/lgtmaybe/commit/89842a7580bec4f6edf54f352de7209daaa6c827))


### Documentation

* add ARCHITECTURE.md and fix stale code comments ([2b2713e](https://github.com/MattJColes/lgtmaybe/commit/2b2713ecaa7f067744f3194d7f17d17dacf72df9))
* add Ayu-dark CLI cards and PR-comment mockups for every scan type ([72ea4be](https://github.com/MattJColes/lgtmaybe/commit/72ea4be291c6e143b1898c324ca4f1e43d29301b))
* add PR review screenshots to README and what-gets-reviewed ([af1a3f5](https://github.com/MattJColes/lgtmaybe/commit/af1a3f5c616f773948ba14c8fef904abb4e7f03b))
* add Trust and Cost explanation and README security/cost callout ([50c83c3](https://github.com/MattJColes/lgtmaybe/commit/50c83c38e356d8e51f2a7ee82877e23bf6d64742))
* add Trust and Cost explanation and README security/cost callout ([87c6a77](https://github.com/MattJColes/lgtmaybe/commit/87c6a77796d6af80f9180d98ff33640ce6fa4057))
* align provider connector docs with the code ([90e0578](https://github.com/MattJColes/lgtmaybe/commit/90e0578509374aa47349eabdd15ae78b0c6b5751))
* correct provider count to six hosted plus local ollama ([d80c6b4](https://github.com/MattJColes/lgtmaybe/commit/d80c6b41530fbebc9bfdb31d3ffac73bcaf79855))
* correct the stale num_ctx default from 16384 to 32768 ([65fa85f](https://github.com/MattJColes/lgtmaybe/commit/65fa85ffd225e52a45c52cf0d519b84b79c85164))
* reframe trust/cost docs around choosing who can trigger reviews ([cfe5fa4](https://github.com/MattJColes/lgtmaybe/commit/cfe5fa4d7d6d95e35a26daef01c94d55aca1771e))
* refresh CLAUDE.md and releasing guide for current state ([e0d8eb5](https://github.com/MattJColes/lgtmaybe/commit/e0d8eb5a39c0e66d3c2d9eff0093f6eb38a5023a))

## [0.1.0](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.0.2...lgtmaybe-v0.1.0) (2026-06-07)


### Miscellaneous Chores

* release 0.1.0 ([3e4fa01](https://github.com/MattJColes/lgtmaybe/commit/3e4fa017d3d79377a4a88123ad9a72b2278dd289))

## [0.0.2](https://github.com/MattJColes/lgtmaybe/compare/lgtmaybe-v0.0.1...lgtmaybe-v0.0.2) (2026-06-07)


### Features

* add local CLI review mode + user-level config ([f0b8035](https://github.com/MattJColes/lgtmaybe/commit/f0b803553178eb89f0ca99cef6547474f4e39f0c))
* agent output format + local AI-fix loop ([425ac2a](https://github.com/MattJColes/lgtmaybe/commit/425ac2a34b2cd26b15ae77119763f72869431220))
* agent output format + local AI-fix loop; drop CLI-posting ollama workflow ([6325033](https://github.com/MattJColes/lgtmaybe/commit/63250336ecda254d1001db5ab9febee81b73888b))
* configurable timeout, drop cost from summary, unblock small local models ([5b79c4e](https://github.com/MattJColes/lgtmaybe/commit/5b79c4e3ea2e319f7b1f47bf9e919e7b44844898))
* configurable timeout, drop cost summary, unblock small local models ([239a93a](https://github.com/MattJColes/lgtmaybe/commit/239a93a4f08f0462e9a2449c30a45f6b5ebb55fa))
* deterministic reviews (temperature=0) + skippable reflection ([d214d38](https://github.com/MattJColes/lgtmaybe/commit/d214d3874643d3a494b70787958a2df2ff4fabd9))
* deterministic reviews (temperature=0) and skippable reflection ([91d8131](https://github.com/MattJColes/lgtmaybe/commit/91d81317bb016660be61ee7c96a5370560311b96))
* eval harness — measure whether a model produces usable reviews ([e928cb0](https://github.com/MattJColes/lgtmaybe/commit/e928cb02759b24f94c0db8bdb9a871e10e1d5a06))
* eval harness — measure whether a model produces usable reviews ([3a37efd](https://github.com/MattJColes/lgtmaybe/commit/3a37efda56fdd54dfc2d6c5f44797f463003ddd5)), closes [#27](https://github.com/MattJColes/lgtmaybe/issues/27)
* expand reviewer scan coverage (logic, tests, docs) and refresh docs ([50a8eca](https://github.com/MattJColes/lgtmaybe/commit/50a8eca14ac50ed13ba8285676a9e99b85072703))
* expand reviewer scan coverage (logic, tests, docs) and refresh docs ([38ea0f9](https://github.com/MattJColes/lgtmaybe/commit/38ea0f927e8a843af7a49d8f2fb8d38800d3825a))
* expose timeout and temperature as GitHub Action inputs ([fab5282](https://github.com/MattJColes/lgtmaybe/commit/fab5282a8207c9aa92fcacff132d5a24784aa8ce))
* expose timeout and temperature as GitHub Action inputs ([1641883](https://github.com/MattJColes/lgtmaybe/commit/164188349def4b361ae85d3440f7f2830107f482))
* local CLI review mode + user-level config ([5613c5e](https://github.com/MattJColes/lgtmaybe/commit/5613c5e33a0259661e130f90a6f1c60266f9f16d))
* parallel tracks — providers, github, engine, config/CLI, docs ([8f9e2cd](https://github.com/MattJColes/lgtmaybe/commit/8f9e2cd25c5e5e2db1ed255b23ce5660a6bb8e09))
* parallel tracks — providers, github, engine, config/CLI, docs ([3baffb6](https://github.com/MattJColes/lgtmaybe/commit/3baffb66dd4db5cd1857849c54a271a01db45d0d))
* per-category fan-out; remove cost cap and approximate cost ([4a54f97](https://github.com/MattJColes/lgtmaybe/commit/4a54f97809c38a0b71848aac63a234b99175a42f))
* per-category fan-out; remove cost cap and approximate cost ([d0536d9](https://github.com/MattJColes/lgtmaybe/commit/d0536d91475a9a38cc1a5f0d7981f83854b4f2eb))
* review diff hunks with surrounding context lines ([1849198](https://github.com/MattJColes/lgtmaybe/commit/184919885cb76e8f608ed8959b6030897f11ab49))
* review diff hunks with surrounding context lines ([07adc5e](https://github.com/MattJColes/lgtmaybe/commit/07adc5e72b549c124a9597a7ae7e50e7ba9adc12))
* step 3 integration — real adapters, slash commands, guards ([4c33a19](https://github.com/MattJColes/lgtmaybe/commit/4c33a190adbd495cb3d32d7154a66b348a7cb42f))
* step 4 packaging — Action, release pipeline, examples, current models ([c60f0dc](https://github.com/MattJColes/lgtmaybe/commit/c60f0dcc099673bbc507511b1cb5407ffc907784))
* step 4 packaging — action.yml, release pipeline, examples, current models ([3a406fe](https://github.com/MattJColes/lgtmaybe/commit/3a406fe8fdfd952b19b7ddcc15d7f376a46a9926))
* structured output for the reflection pass ([c902f10](https://github.com/MattJColes/lgtmaybe/commit/c902f10d8e9c47b7af12c3bbfc14a6e7005339e5))
* structured output for the reflection pass ([4446ffb](https://github.com/MattJColes/lgtmaybe/commit/4446ffb42f7de058e36527e6af8aa92a2ecd77a6))
* structured outputs — constrain models to valid findings JSON ([39d1958](https://github.com/MattJColes/lgtmaybe/commit/39d1958ea5218a5c68797af7a299189b4933b7bd))
* structured outputs — constrain models to valid findings JSON ([413f582](https://github.com/MattJColes/lgtmaybe/commit/413f582bebdb8c11bc1a1536846dd600e84bae59)), closes [#27](https://github.com/MattJColes/lgtmaybe/issues/27)
* wire step 3 integration — real adapters, slash commands, guards ([4c13ec8](https://github.com/MattJColes/lgtmaybe/commit/4c13ec810c406046277aeb3e0b08e355dd320654))


### Bug Fixes

* reliable local reviews — provider-aware timeout/concurrency + fail loud ([d3e0ccc](https://github.com/MattJColes/lgtmaybe/commit/d3e0cccc43fe55c4cc92adfea5163f3d10c4f6c6))
* reliable local reviews — provider-aware timeout/concurrency + fail loud ([8f8474b](https://github.com/MattJColes/lgtmaybe/commit/8f8474b8966a5a9b8550cf7f4ac713b6eebf584d))
* use the factory-resolved model string at completion time ([311d31b](https://github.com/MattJColes/lgtmaybe/commit/311d31b978684d299b78172f25c45714c61c09e4))


### Dependencies

* bump litellm in the python-dependencies group ([8e105f1](https://github.com/MattJColes/lgtmaybe/commit/8e105f12c224c984e0bfa2734094311d88a92d03))


### Documentation

* add CONTRIBUTING.md ([dee443e](https://github.com/MattJColes/lgtmaybe/commit/dee443e02d22fc605382f6462704aa3b8149a4d6))
* add project logo ([c9dcdab](https://github.com/MattJColes/lgtmaybe/commit/c9dcdab9f920271a96ddd2d33a587ea33db6f2db))
* add project logo ([5368472](https://github.com/MattJColes/lgtmaybe/commit/53684728e8c7c1a5f3c81b49efcee49c02ed3548))
* add raster favicons and apple-touch-icon ([a302a32](https://github.com/MattJColes/lgtmaybe/commit/a302a32751561e144fa021fd64ff339fa9c5a859))
* drop max_cost_usd from the user-facing scope summary ([dbad25b](https://github.com/MattJColes/lgtmaybe/commit/dbad25b551e9d96fdd13a7fd771d42b6041ee934))
* explain what gets reviewed, scoping, and output shape ([b43d0b3](https://github.com/MattJColes/lgtmaybe/commit/b43d0b3789f6bb4c5e1c02fdc143304295c3efe5))
* fix CLI usage for the local-only review command ([7e37abb](https://github.com/MattJColes/lgtmaybe/commit/7e37abba2e68ec89c2185a0b9e7bff49baf5b30f))
* fold manual-steps.md into docs/, delete the file ([c69ae5c](https://github.com/MattJColes/lgtmaybe/commit/c69ae5ca2a8f215e41216cd17d290808b1bda244))
* homepage — cover local + Action review, bullet the functionality ([2fb0e58](https://github.com/MattJColes/lgtmaybe/commit/2fb0e58b369912bc4a33d5f7eb301bd87a67dd93))
* homepage copy — tagline, functionality bullets, local + Action review ([02c9e00](https://github.com/MattJColes/lgtmaybe/commit/02c9e001d35564e76c6b0a596c48825e2169c761))
* host the docs on GitHub Pages via MkDocs Material ([9e11a46](https://github.com/MattJColes/lgtmaybe/commit/9e11a46521c6d6c8d064f71df0e532b9a3d84fec))
* left-align homepage tagline ([d85597d](https://github.com/MattJColes/lgtmaybe/commit/d85597d06f7432512de62c2ba48f785219b893ef))
* make the inline/summary feature a paragraph, not a bullet ([0cddca3](https://github.com/MattJColes/lgtmaybe/commit/0cddca3150492b5067875a3ba442831427adc052))
* make the inline/summary feature a paragraph, not a bullet ([1ee8145](https://github.com/MattJColes/lgtmaybe/commit/1ee81453f07922dccaf47b4ae4eeac65dc4cad7e))
* **ollama:** replace codellama with current model recommendations ([0bbe319](https://github.com/MattJColes/lgtmaybe/commit/0bbe319beedd73dee27c8fba986f39f13020a1ce))
* record step 4 packaging in CLAUDE.md ([9db1ba7](https://github.com/MattJColes/lgtmaybe/commit/9db1ba7d60093db62585c961a9b37ba45503bd18))
* theme to logo colours, center hero, note context-line review ([0956e61](https://github.com/MattJColes/lgtmaybe/commit/0956e617bff3625513c26472479d7977815dd7bd))
* theme to logo colours, center hero, note context-line review ([b831b1e](https://github.com/MattJColes/lgtmaybe/commit/b831b1eaf9848e43fb87d03f1650ca9003e68894))
* trim manual-steps to remaining human-only actions ([8ccd3d5](https://github.com/MattJColes/lgtmaybe/commit/8ccd3d5f9e98071f012121cb789e4567cc7a4aa6))

## Changelog
