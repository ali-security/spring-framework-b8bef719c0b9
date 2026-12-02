/*
 * Copyright 2002-2021 the original author or authors.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      https://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package org.springframework.beans;

import java.util.List;

import org.junit.jupiter.api.Test;

import org.springframework.beans.testfixture.beans.TestBean;
import org.springframework.util.AutoPopulatingList;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatExceptionOfType;

/**
 * Specific {@link DirectFieldAccessor} tests.
 *
 * @author Jose Luis Martin
 * @author Chris Beams
 * @author Stephane Nicoll
 */
class DirectFieldAccessorTests extends AbstractPropertyAccessorTests {

	@Override
	protected DirectFieldAccessor createAccessor(Object target) {
		return new DirectFieldAccessor(target);
	}


	@Test
	void withShadowedField() {
		final StringBuilder sb = new StringBuilder();

		TestBean target = new TestBean() {
			@SuppressWarnings("unused")
			StringBuilder name = sb;
		};

		DirectFieldAccessor dfa = createAccessor(target);
		assertThat(dfa.getPropertyType("name")).isEqualTo(StringBuilder.class);
		assertThat(dfa.getPropertyValue("name")).isEqualTo(sb);
	}

	@Test
	void setPropertyValueSelfPopulatingListWithinAutoGrowLimit() {
		AutoPopulatingListHolder target = new AutoPopulatingListHolder();
		DirectFieldAccessor dfa = createAccessor(target);
		dfa.setAutoGrowNestedPaths(true);
		dfa.setAutoGrowCollectionLimit(256);

		dfa.setPropertyValue("items[255].name", "test");
		assertThat(target.items).hasSize(256);
		assertThat(target.items.get(255).getName()).isEqualTo("test");
	}

	@Test
	void setPropertyValueSelfPopulatingListBeyondAutoGrowLimit() {
		AutoPopulatingListHolder target = new AutoPopulatingListHolder();
		DirectFieldAccessor dfa = createAccessor(target);
		dfa.setAutoGrowNestedPaths(true);
		dfa.setAutoGrowCollectionLimit(256);

		assertThatExceptionOfType(InvalidPropertyException.class).isThrownBy(() ->
				dfa.setPropertyValue("items[1000].name", "test"))
			.withMessageContaining("Cannot get element with index 1000 from List of size 0");
		assertThat(target.items).isEmpty();
	}


	private static class AutoPopulatingListHolder {

		private final List<TestBean> items = new AutoPopulatingList<>(TestBean.class);
	}

}
