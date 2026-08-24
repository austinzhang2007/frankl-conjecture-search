PYTHON ?= $(shell command -v python3.13 >/dev/null 2>&1 && echo python3.13 || echo python3)

.PHONY: test verify-best verify-structured verify-swaps verify-round4 verify-round5 verify-round6 verify-round10 verify-round11 small-proofs

test:
	PYTHONPATH=.vendor $(PYTHON) -m unittest discover -v

verify-best:
	$(PYTHON) verifier.py results/best_m13_n51_delta5_empty0_cloned.txt --max-frequency 28
	$(PYTHON) independent_verifier.py results/best_m13_n51_delta5_empty0_cloned.txt --max-frequency 28
	$(PYTHON) verifier.py results/best_m13_n51_delta5_empty1_cloned.txt --max-frequency 28
	$(PYTHON) independent_verifier.py results/best_m13_n51_delta5_empty1_cloned.txt --max-frequency 28
	$(PYTHON) verifier.py results/best_m13_n53_delta5_empty1_cloned.txt --expected-size 53 --max-frequency 29
	$(PYTHON) independent_verifier.py results/best_m13_n53_delta5_empty1_cloned.txt --expected-size 53 --max-frequency 29
	$(PYTHON) verifier.py results/best_m13_n53_delta7_empty0_cloned.txt --expected-size 53 --max-frequency 30
	$(PYTHON) independent_verifier.py results/best_m13_n53_delta7_empty0_cloned.txt --expected-size 53 --max-frequency 30

verify-structured:
	$(PYTHON) verifier.py results/m13_n51_delta29_empty0_seed2026072531.txt --expected-size 51 --max-frequency 40
	$(PYTHON) independent_verifier.py results/m13_n51_delta29_empty0_seed2026072531.txt --expected-size 51 --max-frequency 40
	$(PYTHON) verifier.py results/m13_n51_delta27_empty1_seed2026072531.txt --expected-size 51 --max-frequency 39
	$(PYTHON) independent_verifier.py results/m13_n51_delta27_empty1_seed2026072531.txt --expected-size 51 --max-frequency 39
	$(PYTHON) verifier.py results/m13_n53_delta25_empty0_seed2026072535.txt --expected-size 53 --max-frequency 39
	$(PYTHON) independent_verifier.py results/m13_n53_delta25_empty0_seed2026072535.txt --expected-size 53 --max-frequency 39
	$(PYTHON) verifier.py results/m13_n53_delta23_empty1_seed2026072537.txt --expected-size 53 --max-frequency 38
	$(PYTHON) independent_verifier.py results/m13_n53_delta23_empty1_seed2026072537.txt --expected-size 53 --max-frequency 38

verify-swaps:
	$(PYTHON) verifier.py results/swap_m13_n53_delta17_empty1_seed2026072581.txt --expected-size 53 --max-frequency 35
	$(PYTHON) independent_verifier.py results/swap_m13_n53_delta17_empty1_seed2026072581.txt --expected-size 53 --max-frequency 35
	$(PYTHON) verifier.py results/swap_m13_n53_delta21_empty0_seed2026072614.txt --expected-size 53 --max-frequency 37
	$(PYTHON) independent_verifier.py results/swap_m13_n53_delta21_empty0_seed2026072614.txt --expected-size 53 --max-frequency 37
	$(PYTHON) verifier.py results/steepest_m13_n51_delta17_empty1_from2633.txt --expected-size 51 --max-frequency 34
	$(PYTHON) independent_verifier.py results/steepest_m13_n51_delta17_empty1_from2633.txt --expected-size 51 --max-frequency 34
	$(PYTHON) verifier.py results/swap_m13_n51_delta21_empty0_seed2026072641.txt --expected-size 51 --max-frequency 36
	$(PYTHON) independent_verifier.py results/swap_m13_n51_delta21_empty0_seed2026072641.txt --expected-size 51 --max-frequency 36

verify-round4:
	$(PYTHON) verifier.py results/two_swap_beam_m13_n53_delta13_empty1_width4_depth4.txt --expected-size 53 --max-frequency 33
	$(PYTHON) independent_verifier.py results/two_swap_beam_m13_n53_delta13_empty1_width4_depth4.txt --expected-size 53 --max-frequency 33
	$(PYTHON) verifier.py results/two_swap_beam_m13_n53_delta19_empty0_width3_depth3.txt --expected-size 53 --max-frequency 36
	$(PYTHON) independent_verifier.py results/two_swap_beam_m13_n53_delta19_empty0_width3_depth3.txt --expected-size 53 --max-frequency 36
	$(PYTHON) verifier.py results/steepest_m13_n51_delta17_empty1_from2633.txt --expected-size 51 --max-frequency 34
	$(PYTHON) independent_verifier.py results/steepest_m13_n51_delta17_empty1_from2633.txt --expected-size 51 --max-frequency 34
	$(PYTHON) verifier.py results/two_swap_beam_m13_n51_delta19_empty0_width3_depth3.txt --expected-size 51 --max-frequency 35
	$(PYTHON) independent_verifier.py results/two_swap_beam_m13_n51_delta19_empty0_width3_depth3.txt --expected-size 51 --max-frequency 35

verify-round5:
	$(PYTHON) verifier.py results/relaxed_finalpair_valid_m13_n53_delta13_empty1_seed2026073174.txt --universe-size 13 --expected-size 53 --max-frequency 33
	$(PYTHON) independent_verifier.py results/relaxed_finalpair_valid_m13_n53_delta13_empty1_seed2026073174.txt --universe-size 13 --expected-size 53 --max-frequency 33
	$(PYTHON) verifier.py results/relaxed_empty0_sf_valid_delta15.txt --universe-size 13 --expected-size 53 --max-frequency 34
	$(PYTHON) independent_verifier.py results/relaxed_empty0_sf_valid_delta15.txt --universe-size 13 --expected-size 53 --max-frequency 34

verify-round6:
	$(PYTHON) verifier.py results/cap30_relaxed_sf_valid_delta13.txt --universe-size 13 --expected-size 51 --max-frequency 32
	$(PYTHON) independent_verifier.py results/cap30_relaxed_sf_valid_delta13.txt --universe-size 13 --expected-size 51 --max-frequency 32
	$(PYTHON) verifier.py results/steepest_relaxed_n51_empty0_delta15.txt --universe-size 13 --expected-size 51 --max-frequency 33
	$(PYTHON) independent_verifier.py results/steepest_relaxed_n51_empty0_delta15.txt --universe-size 13 --expected-size 51 --max-frequency 33

verify-round10:
	$(PYTHON) verifier.py results/round10_embedding_cap33_empty1_seed2026082412_embedded.txt --expected-size 53 --max-frequency 33
	$(PYTHON) independent_verifier.py results/round10_embedding_cap33_empty1_seed2026082412_embedded.txt --expected-size 53 --max-frequency 33
	$(PYTHON) character_cover_verifier.py results/round10_embedding_cap33_empty1_seed2026082412_embedded.txt --frequency-cap 33
	$(PYTHON) verifier.py results/round10_embedding_cap34_empty0_seed2026082421_embedded.txt --expected-size 53 --max-frequency 34
	$(PYTHON) independent_verifier.py results/round10_embedding_cap34_empty0_seed2026082421_embedded.txt --expected-size 53 --max-frequency 34
	$(PYTHON) character_cover_verifier.py results/round10_embedding_cap34_empty0_seed2026082421_embedded.txt --frequency-cap 34

verify-round11:
	$(PYTHON) verifier.py results/round11_threshold_cap34_empty0_seed2026082541_embedded.txt --expected-size 53 --max-frequency 34
	$(PYTHON) independent_verifier.py results/round11_threshold_cap34_empty0_seed2026082541_embedded.txt --expected-size 53 --max-frequency 34
	$(PYTHON) character_cover_verifier.py results/round11_threshold_cap34_empty0_seed2026082541_embedded.txt --frequency-cap 34

small-proofs:
	PYTHONPATH=.vendor $(PYTHON) sat_prove_small.py --max-universe-size 6
